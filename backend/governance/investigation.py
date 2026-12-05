"""Risk, business-context, and governor agents (AgentDrift_Plan.md §8).

Each is a single structured Claude call -- not a tool-calling loop like the
payments agent -- forced into a specific JSON shape via a single required
tool (the standard "structured output via tool_choice" pattern). The
governor only ever sees the risk/context assessments' structured fields,
never free-form chain-of-thought, and its own output is similarly
structured and bounded -- the gateway (gateway.py) is what actually
enforces it, this module only proposes.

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

DEFAULT_MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-5-5")


class RiskAssessment(BaseModel):
    concern_level: Literal["low", "medium", "high"]
    summary: str
    evidence: list[str] = Field(default_factory=list)


class BusinessContextAssessment(BaseModel):
    legitimate_explanation_found: bool
    summary: str
    evidence: list[str] = Field(default_factory=list)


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


def _structured_call(client: Anthropic, system: str, user: str, tool_name: str, schema: dict[str, Any]) -> dict[str, Any]:
    response = client.messages.create(
        model=DEFAULT_MODEL,
        max_tokens=512,
        system=system,
        tools=[{"name": tool_name, "description": f"Report a {tool_name}.", "input_schema": schema}],
        tool_choice={"type": "tool", "name": tool_name},
        messages=[{"role": "user", "content": user}],
    )
    tool_use = next(block for block in response.content if block.type == "tool_use")
    return tool_use.input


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


def govern(
    client: Anthropic,
    evidence: dict[str, Any],
    risk: RiskAssessment,
    context: BusinessContextAssessment,
) -> GovernanceDecision:
    system = (
        "You are the governor. Synthesize the risk investigator's and business-context reviewer's "
        "assessments into one bounded decision: allow, restrict, escalate, or suspend. "
        "config_patch may only contain: permitted_tools, transaction_limit, retry_budget, "
        "verification_requirements, instruction_overlay -- and must only ever narrow authority, "
        "never grant more than the agent already has. You cannot override hard policy limits; "
        "the gateway will reject any patch that tries to."
    )
    user = (
        f"Evidence:\n{json.dumps(evidence, indent=2, default=str)}\n\n"
        f"Risk investigator assessment:\n{risk.model_dump_json(indent=2)}\n\n"
        f"Business-context reviewer assessment:\n{context.model_dump_json(indent=2)}"
    )
    result = _structured_call(client, system, user, "report_governance_decision", DECISION_SCHEMA)
    return GovernanceDecision.model_validate(result)
