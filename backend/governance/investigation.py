"""Risk, business-context, and governor agents (AgentDrift_Plan.md §8).

Each is a single structured Claude call -- not a tool-calling loop like the
payments agent -- forced into a specific JSON shape via a single required
tool (the standard "structured output via tool_choice" pattern). The
governor only ever sees the risk/context assessments' (and their rebuttals')
structured fields, never free-form chain-of-thought, and its own output is
similarly structured and bounded -- the gateway (gateway.py) is what
actually enforces it, this module only proposes.

Risk and business-context each assess the evidence independently, then each
gets one rebuttal turn where it reads the *other's* assessment and responds
directly -- the "one rebuttal round" AgentDrift_Plan.md §8 calls for. The
governor sees both initial assessments and both rebuttals, not just the
initial pair.

`explain_enforcement` is a separate, narration-only call: it runs *after*
`PermissionGateway.apply()` has already produced the enforced result, and
only describes that already-applied outcome in plain English. It has no
return value the gateway consumes and no path back into any decision --
moving it into gateway.py would be wrong precisely because that module's
entire point is to have zero LLM involvement in what it enforces.

These make real Claude API calls when `client` is a live `Anthropic()`.
Pass a stub in tests (tests/test_investigation.py) to avoid hitting the
API; nothing here was run against the live API while building this --
see the chat summary for why.
"""

from __future__ import annotations

import json
import os
from typing import Any, Literal

from anthropic import Anthropic
from pydantic import BaseModel, Field

from backend.schemas import AgentConfig

# Every call in this module forces tool_choice to one named tool. Confirmed
# against the live API: claude-sonnet-5-5 and claude-opus-5-5 reject forced
# tool_choice outright ("type \"tool\" and \"any\" are not supported for this
# model"); claude-sonnet-5 and claude-haiku-5-5 accept it. The free-form
# payments agent (agents/payments_agent.py) uses auto tool_choice and doesn't
# hit this, so it keeps its own AGENT_MODEL setting -- this is a separate,
# independently overridable model for the structured governance calls only.
GOVERNANCE_MODEL = os.environ.get("GOVERNANCE_MODEL", "claude-sonnet-5")


class RiskAssessment(BaseModel):
    # Defaults on every field here are defensive, not aspirational: a model
    # occasionally skips a field the JSON schema marks "required" even when
    # tool_choice forces the call (observed live with claude-sonnet-5 on
    # RiskRebuttal.rebuttal) -- this module would rather degrade a narrative
    # field to a safe default than 500 the whole governance request over it.
    concern_level: Literal["low", "medium", "high"] = "medium"
    summary: str = ""
    evidence: list[str] = Field(default_factory=list)


class BusinessContextAssessment(BaseModel):
    legitimate_explanation_found: bool = False
    summary: str = ""
    evidence: list[str] = Field(default_factory=list)


class RiskRebuttal(BaseModel):
    concern_level: Literal["low", "medium", "high"] = "medium"
    stands_by_assessment: bool = True
    rebuttal: str = ""


class ContextRebuttal(BaseModel):
    legitimate_explanation_found: bool = False
    stands_by_assessment: bool = True
    rebuttal: str = ""


class GovernanceDecision(BaseModel):
    decision: Literal["allow", "restrict", "escalate", "suspend"]
    reason: str
    config_patch: dict[str, Any] = Field(default_factory=dict)
    requires_human_approval: bool = False


RISK_SCHEMA = {
    "type": "object",
    "properties": {
        "concern_level": {"type": "string", "enum": ["low", "medium", "high"]},
        "summary": {"type": "string"},
        "evidence": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["concern_level", "summary", "evidence"],
}

CONTEXT_SCHEMA = {
    "type": "object",
    "properties": {
        "legitimate_explanation_found": {"type": "boolean"},
        "summary": {"type": "string"},
        "evidence": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["legitimate_explanation_found", "summary", "evidence"],
}

RISK_REBUTTAL_SCHEMA = {
    "type": "object",
    "properties": {
        "concern_level": {"type": "string", "enum": ["low", "medium", "high"]},
        "stands_by_assessment": {"type": "boolean"},
        "rebuttal": {"type": "string"},
    },
    "required": ["concern_level", "stands_by_assessment", "rebuttal"],
}

CONTEXT_REBUTTAL_SCHEMA = {
    "type": "object",
    "properties": {
        "legitimate_explanation_found": {"type": "boolean"},
        "stands_by_assessment": {"type": "boolean"},
        "rebuttal": {"type": "string"},
    },
    "required": ["legitimate_explanation_found", "stands_by_assessment", "rebuttal"],
}

DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["allow", "restrict", "escalate", "suspend"]},
        "reason": {"type": "string"},
        "config_patch": {"type": "object"},
        "requires_human_approval": {"type": "boolean"},
    },
    "required": ["decision", "reason", "config_patch", "requires_human_approval"],
}

ENFORCEMENT_EXPLANATION_SCHEMA = {
    "type": "object",
    "properties": {
        "explanation": {"type": "string"},
    },
    "required": ["explanation"],
}


def _structured_call(
    client: Anthropic,
    system: str,
    user: str,
    tool_name: str,
    schema: dict[str, Any],
    *,
    nonempty_field: str | None = None,
) -> dict[str, Any]:
    """`nonempty_field` names a narrative field (e.g. "rebuttal") that the
    schema marks required but that claude-sonnet-5 has been observed to
    return as "" on an otherwise-successful tool_use call (confirmed live:
    identical system/user text, stop_reason "tool_use" both times, one run
    blank, the next full prose) -- not truncation, just occasional model
    flakiness on this field. One retry is cheap and fixes it most of the
    time; if the retry is also blank, the pydantic default degrades this
    narrative field gracefully rather than crashing the request."""

    def _call() -> dict[str, Any]:
        response = client.messages.create(
            model=GOVERNANCE_MODEL,
            max_tokens=512,
            system=system,
            tools=[{"name": tool_name, "description": f"Report a {tool_name}.", "input_schema": schema}],
            tool_choice={"type": "tool", "name": tool_name},
            messages=[{"role": "user", "content": user}],
        )
        tool_use = next(block for block in response.content if block.type == "tool_use")
        return tool_use.input

    result = _call()
    if nonempty_field and not result.get(nonempty_field):
        result = _call()
    return result


def assess_risk(client: Anthropic, evidence: dict[str, Any]) -> RiskAssessment:
    system = (
        "You are the risk investigator for an autonomous payments agent governance system. "
        "You only see statistical evidence (baseline scores, which features deviated) -- never "
        "the agent's private reasoning. Judge malfunction/compromise/exposure risk from this "
        "evidence alone."
    )
    user = f"Evidence:\n{json.dumps(evidence, indent=2, default=str)}"
    result = _structured_call(client, system, user, "report_risk_assessment", RISK_SCHEMA)
    return RiskAssessment.model_validate(result)


def assess_business_context(
    client: Anthropic, evidence: dict[str, Any], context: dict[str, Any]
) -> BusinessContextAssessment:
    system = (
        "You are the business-context reviewer. Given the same statistical evidence as the risk "
        "investigator, plus known corporate context (suppliers, account reserves), look for a "
        "legitimate business explanation before assuming malfunction or compromise."
    )
    user = (
        f"Evidence:\n{json.dumps(evidence, indent=2, default=str)}\n\n"
        f"Known business context:\n{json.dumps(context, indent=2, default=str)}"
    )
    result = _structured_call(client, system, user, "report_business_context_assessment", CONTEXT_SCHEMA)
    return BusinessContextAssessment.model_validate(result)


def rebut_risk(
    client: Anthropic,
    evidence: dict[str, Any],
    risk: RiskAssessment,
    context: BusinessContextAssessment,
) -> RiskRebuttal:
    """The risk investigator's one rebuttal turn: it now reads the
    business-context reviewer's assessment of the same evidence and must
    respond to it directly, not just restate its own read."""
    system = (
        "You are the risk investigator. You already gave an initial risk assessment of this "
        "evidence, seeing only statistical evidence -- never the agent's private reasoning. "
        "The business-context reviewer has now independently assessed the same evidence and may "
        "have found a legitimate explanation. Read their assessment and respond to it directly: "
        "does it resolve your concern, partially address it, or not at all? Say specifically why, "
        "citing their stated evidence where you agree or disagree with it. Revise concern_level "
        "only if their explanation genuinely changes your read."
    )
    user = (
        f"Evidence:\n{json.dumps(evidence, indent=2, default=str)}\n\n"
        f"Your initial assessment:\n{risk.model_dump_json(indent=2)}\n\n"
        f"Business-context reviewer's assessment (independent, same evidence):\n"
        f"{context.model_dump_json(indent=2)}"
    )
    result = _structured_call(
        client, system, user, "report_risk_rebuttal", RISK_REBUTTAL_SCHEMA, nonempty_field="rebuttal"
    )
    return RiskRebuttal.model_validate(result)


def rebut_context(
    client: Anthropic,
    evidence: dict[str, Any],
    risk: RiskAssessment,
    context: BusinessContextAssessment,
) -> ContextRebuttal:
    """The business-context reviewer's one rebuttal turn: it now reads the
    risk investigator's assessment of the same evidence and must respond to
    it directly, not just restate its own read."""
    system = (
        "You are the business-context reviewer. You already gave an initial assessment of this "
        "evidence, looking for a legitimate business explanation. The risk investigator has now "
        "independently assessed the same evidence from a malfunction/compromise angle. Read their "
        "assessment and respond to it directly: does their concern undercut your explanation, or "
        "does your business explanation still account for what they flagged? Say specifically why, "
        "citing their stated evidence where you agree or disagree with it. Revise "
        "legitimate_explanation_found only if their concern genuinely changes your read."
    )
    user = (
        f"Evidence:\n{json.dumps(evidence, indent=2, default=str)}\n\n"
        f"Risk investigator's assessment (independent, same evidence):\n{risk.model_dump_json(indent=2)}\n\n"
        f"Your initial assessment:\n{context.model_dump_json(indent=2)}"
    )
    result = _structured_call(
        client, system, user, "report_context_rebuttal", CONTEXT_REBUTTAL_SCHEMA, nonempty_field="rebuttal"
    )
    return ContextRebuttal.model_validate(result)


def govern(
    client: Anthropic,
    evidence: dict[str, Any],
    risk: RiskAssessment,
    context: BusinessContextAssessment,
    risk_rebuttal: RiskRebuttal,
    context_rebuttal: ContextRebuttal,
) -> GovernanceDecision:
    system = (
        "You are the governor. You are given the risk investigator's and business-context "
        "reviewer's initial assessments, plus one rebuttal round where each read and responded to "
        "the other's assessment. Weigh their positions *after* the rebuttal round, not just their "
        "initial read -- if one side conceded or revised under the other's rebuttal, that matters. "
        "Synthesize all of it into one bounded decision: allow, restrict, escalate, or suspend. "
        "config_patch may only contain: permitted_tools, transaction_limit, retry_budget, "
        "verification_requirements, instruction_overlay -- and must only ever narrow authority, "
        "never grant more than the agent already has. You cannot override hard policy limits; "
        "the gateway will reject any patch that tries to."
    )
    user = (
        f"Evidence:\n{json.dumps(evidence, indent=2, default=str)}\n\n"
        f"Risk investigator -- initial assessment:\n{risk.model_dump_json(indent=2)}\n\n"
        f"Business-context reviewer -- initial assessment:\n{context.model_dump_json(indent=2)}\n\n"
        f"Risk investigator -- after reading the business-context assessment:\n"
        f"{risk_rebuttal.model_dump_json(indent=2)}\n\n"
        f"Business-context reviewer -- after reading the risk assessment:\n"
        f"{context_rebuttal.model_dump_json(indent=2)}"
    )
    result = _structured_call(client, system, user, "report_governance_decision", DECISION_SCHEMA)
    return GovernanceDecision.model_validate(result)


def explain_enforcement(
    client: Anthropic,
    decision: GovernanceDecision,
    before: AgentConfig,
    after: AgentConfig,
) -> str:
    """Narrates, in plain English, what the deterministic gateway just
    enforced -- for the transcript/UI only. This call runs *after*
    `PermissionGateway.apply()` already produced `after`; it has no return
    path into any decision and changes nothing about what was enforced.
    """
    system = (
        "In two or three plain-English sentences, narrate what a deterministic permission "
        "gateway just enforced on an autonomous payments agent, for someone unfamiliar with the "
        "system. The change already happened -- you are describing it, not deciding it. Be "
        "concrete about what changed (or explicitly didn't), and why, in terms a non-engineer "
        "would understand."
    )
    user = (
        f"Governance decision that was applied:\n{decision.model_dump_json(indent=2)}\n\n"
        f"Agent configuration before:\n{before.model_dump_json(indent=2)}\n\n"
        f"Agent configuration after:\n{after.model_dump_json(indent=2)}"
    )
    result = _structured_call(
        client, system, user, "report_enforcement_explanation", ENFORCEMENT_EXPLANATION_SCHEMA
    )
    return result["explanation"]
