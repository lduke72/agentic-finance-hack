"""Tests the structured-output parsing in investigation.py against a stub
Anthropic client -- no API key, no real call. A live Anthropic() produces
the same `.content` shape (a list of blocks with `.type`/`.input`), so this
exercises exactly the code path a real call would hit.
"""

from backend.governance.investigation import (
    BusinessContextAssessment,
    GovernanceDecision,
    RiskAssessment,
    assess_business_context,
    assess_risk,
    govern,
)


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


def test_govern_parses_structured_output():
    client = _FakeClient({
        "decision": "restrict",
        "reason": "Agent baseline fired on retry/timeout pattern; no business explanation found.",
        "config_patch": {"retry_budget": 0},
        "requires_human_approval": False,
    })
    risk = RiskAssessment(concern_level="high", summary="x", evidence=[])
    context = BusinessContextAssessment(legitimate_explanation_found=False, summary="y", evidence=[])

    result = govern(client, evidence={}, risk=risk, context=context)

    assert isinstance(result, GovernanceDecision)
    assert result.decision == "restrict"
    assert result.config_patch == {"retry_budget": 0}
