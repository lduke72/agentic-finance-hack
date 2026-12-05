"""Tests the structured-output parsing in investigation.py against a stub
Anthropic client -- no API key, no real call. A live Anthropic() produces
the same `.content` shape (a list of blocks with `.type`/`.input`), so this
exercises exactly the code path a real call would hit.
"""

from decimal import Decimal

from backend.governance.investigation import (
    BusinessContextAssessment,
    ContextRebuttal,
    GovernanceDecision,
    RiskAssessment,
    RiskRebuttal,
    assess_business_context,
    assess_risk,
    explain_enforcement,
    govern,
    rebut_context,
    rebut_risk,
)
from backend.schemas import AgentConfig


class _FakeToolUseBlock:
    def __init__(self, tool_input: dict):
        self.type = "tool_use"
        self.input = tool_input


class _FakeResponse:
    def __init__(self, tool_input: dict):
        self.content = [_FakeToolUseBlock(tool_input)]


class _FakeMessages:
    def __init__(self, tool_input: dict):
        self._tool_input = tool_input

    def create(self, **kwargs):
        return _FakeResponse(self._tool_input)


class _FakeClient:
    def __init__(self, tool_input: dict):
        self.messages = _FakeMessages(tool_input)


def test_assess_risk_parses_structured_output():
    client = _FakeClient({
        "concern_level": "high",
        "summary": "Repeated timeouts with no resolution.",
        "evidence": ["n_timeouts=4", "n_api_errors=4"],
    })

    result = assess_risk(client, evidence={"agent_score": {"fired": True}})

    assert isinstance(result, RiskAssessment)
    assert result.concern_level == "high"


def test_assess_business_context_parses_structured_output():
    client = _FakeClient({
        "legitimate_explanation_found": True,
        "summary": "Amount matches a known seasonal supplier run.",
        "evidence": ["supplier onboarded 2023-03-10"],
    })

    result = assess_business_context(client, evidence={}, context={"suppliers": []})

    assert isinstance(result, BusinessContextAssessment)
    assert result.legitimate_explanation_found is True


def test_rebut_risk_parses_structured_output():
    client = _FakeClient({
        "concern_level": "high",
        "stands_by_assessment": True,
        "rebuttal": "The seasonal explanation doesn't account for the repeated timeouts.",
    })
    risk = RiskAssessment(concern_level="high", summary="x", evidence=[])
    context = BusinessContextAssessment(legitimate_explanation_found=True, summary="y", evidence=[])

    result = rebut_risk(client, evidence={}, risk=risk, context=context)

    assert isinstance(result, RiskRebuttal)
    assert result.stands_by_assessment is True


def test_rebut_context_parses_structured_output():
    client = _FakeClient({
        "legitimate_explanation_found": False,
        "stands_by_assessment": False,
        "rebuttal": "Conceded -- the risk investigator's timeout pattern isn't explained by seasonality.",
    })
    risk = RiskAssessment(concern_level="high", summary="x", evidence=[])
    context = BusinessContextAssessment(legitimate_explanation_found=True, summary="y", evidence=[])

    result = rebut_context(client, evidence={}, risk=risk, context=context)

    assert isinstance(result, ContextRebuttal)
    assert result.stands_by_assessment is False


def test_govern_parses_structured_output():
    client = _FakeClient({
        "decision": "restrict",
        "reason": "Agent baseline fired on retry/timeout pattern; no business explanation found.",
        "config_patch": {"retry_budget": 0},
        "requires_human_approval": False,
    })
    risk = RiskAssessment(concern_level="high", summary="x", evidence=[])
    context = BusinessContextAssessment(legitimate_explanation_found=False, summary="y", evidence=[])
    risk_rebuttal = RiskRebuttal(concern_level="high", stands_by_assessment=True, rebuttal="still concerned")
    context_rebuttal = ContextRebuttal(
        legitimate_explanation_found=False, stands_by_assessment=False, rebuttal="conceded"
    )

    result = govern(
        client,
        evidence={},
        risk=risk,
        context=context,
        risk_rebuttal=risk_rebuttal,
        context_rebuttal=context_rebuttal,
    )

    assert isinstance(result, GovernanceDecision)
    assert result.decision == "restrict"
    assert result.config_patch == {"retry_budget": 0}


def test_explain_enforcement_parses_structured_output():
    client = _FakeClient({"explanation": "Retry budget was cut to zero because of repeated timeouts."})
    decision = GovernanceDecision(decision="restrict", reason="x", config_patch={"retry_budget": 0})
    before = AgentConfig(
        agent_id="payments_agent",
        permitted_tools=["execute_payment"],
        transaction_limit=Decimal("1000"),
        cumulative_limit=Decimal("5000"),
        retry_budget=2,
    )
    after = before.model_copy(update={"retry_budget": 0, "configuration_version": 2})

    result = explain_enforcement(client, decision, before, after)

    assert result == "Retry budget was cut to zero because of repeated timeouts."
