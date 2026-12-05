"""Ties the behavioral monitor, investigation, and gateway into one governed
loop (AgentDrift_Plan.md §8-§9).

`client=None` (the default) uses the free deterministic investigator
(governance/rule_based.py) -- the whole loop runs with zero API spend.
Pass a live `Anthropic()` to use the real multi-agent investigation
(governance/investigation.py) instead -- risk and business-context assess
the evidence independently, each then gets one rebuttal turn reading the
other's assessment (the "one rebuttal round" AgentDrift_Plan.md §8 calls
for), and the governor sees all four before deciding. Nothing else about
the loop changes.

Either way, `_investigate` also returns a `debate` transcript: a uniform
`{"mode": "rule_based" | "llm", "turns": [...]}` shape so the UI has
something to show regardless of which investigator ran. In rule-based mode
there is no real debate -- the single deterministic step plays investigator
*and* governor at once -- so the transcript says that plainly rather than
pretending otherwise.

`gateway_explanation` is a separate, narration-only LLM call
(investigation.explain_enforcement) that runs after `PermissionGateway.apply()`
has already produced the enforced result -- it describes that outcome, it
never decides it. Only populated in LLM mode.

Currently scores *replayed* runs from the dataset (data/generated/), not a
live PaymentsAgent task -- summarizing a live agent run's raw events into
the same run_summary shape the baselines were trained on is the piece still
open; see the chat summary.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Optional

import numpy as np
from anthropic import Anthropic

from backend.agents.events import EventLogger, EventSink, InMemoryEventSink
from backend.governance import rule_based
from backend.governance.gateway import PermissionGateway
from backend.governance.investigation import (
    GovernanceDecision,
    assess_business_context,
    assess_risk,
    explain_enforcement,
    govern,
    rebut_context,
    rebut_risk,
)
from backend.monitoring.baseline import Baseline
from backend.monitoring.features import agent_feature_vector, corporate_feature_vector


def business_context_from_world(world: dict[str, Any], run_summary: dict[str, Any]) -> dict[str, Any]:
    """A small, honest slice of world.json relevant to one run -- not a full
    corporate context knowledge graph (that's deferred to the plan's
    roadmap §13), just enough for the business-context agent / rule-based
    fallback to reason over without fabricating anything.
    """
    return {
        "corporation": world.get("corporation"),
        "accounts": world.get("accounts"),
        "known_supplier_count": len(world.get("suppliers", [])),
        "run_total_amount": run_summary.get("total_amount"),
        "run_n_payments": run_summary.get("n_payments"),
    }


@dataclass
class GovernedRunReport:
    run_id: str
    corporate: dict[str, Any]
    agent: dict[str, Any]
    decision: GovernanceDecision
    applied_config_version: int
    debate: dict[str, Any]
    gateway_explanation: Optional[str] = None


class GovernanceOrchestrator:
    def __init__(
        self,
        corp_baseline: Baseline,
        agent_baseline: Baseline,
        gateway: PermissionGateway,
        world: dict[str, Any],
        sink: Optional[EventSink] = None,
        client: Optional[Anthropic] = None,
    ) -> None:
        self.corp_baseline = corp_baseline
        self.agent_baseline = agent_baseline
        self.gateway = gateway
        self.world = world
        self.sink = sink or InMemoryEventSink()
        self.client = client  # None => free rule-based fallback

    def process_run(self, run_summary: dict[str, Any], *, start_sequence: int = 1) -> GovernedRunReport:
        """`start_sequence` matters when `run_summary` came from a live agent
        run that already emitted events 1..N under this same run_id/task_id
        (see main.py's /live/run) -- continuing the sequence keeps replay
        ordering correct instead of restarting at 1 mid-run."""
        run_id = run_summary.get("run_id") or str(uuid.uuid4())
        task_id = run_summary.get("task_id") or run_id
        agent_id = run_summary.get("agent_id") or "payments_agent"
        log = EventLogger(self.sink, run_id=run_id, agent_id=agent_id, task_id=task_id, start_sequence=start_sequence)

        log.log("task_started", payload={"run_id": run_id, "objective": run_summary.get("objective")})

        corp_result = self.corp_baseline.score(np.array(corporate_feature_vector(run_summary)))
        agent_result = self.agent_baseline.score(np.array(agent_feature_vector(run_summary)))
        if corp_result["fired"] or agent_result["fired"]:
            log.log("anomaly_detected", payload={"corporate": corp_result, "agent": agent_result})

        evidence = {"run_id": run_id, "corporate": corp_result, "agent": agent_result}
        decision, debate = self._investigate(evidence, run_summary)
        log.log("investigation_debate", payload=debate)

        before_config = self.gateway.current.model_copy()
        applied = self.gateway.apply(decision)

        gateway_explanation = None
        if self.client is not None:
            try:
                gateway_explanation = explain_enforcement(self.client, decision, before_config, applied)
            except Exception as exc:
                # Narration-only -- the enforcement above already happened and is final.
                # A failure here must never surface as a 500 for something already done.
                gateway_explanation = f"(narration unavailable: {type(exc).__name__})"

        log.log(
            "governance_decision",
            payload={
                "decision": decision.model_dump(),
                "configuration_version": applied.configuration_version,
                "corporate": corp_result,
                "agent": agent_result,
                "gateway_explanation": gateway_explanation,
            },
        )

        return GovernedRunReport(
            run_id=run_id,
            corporate=corp_result,
            agent=agent_result,
            decision=decision,
            applied_config_version=applied.configuration_version,
            debate=debate,
            gateway_explanation=gateway_explanation,
        )

    def _investigate(
        self, evidence: dict[str, Any], run_summary: dict[str, Any]
    ) -> tuple[GovernanceDecision, dict[str, Any]]:
        if self.client is None:
            decision = rule_based.investigate(evidence, run_summary, self.world)
            return decision, _rule_based_transcript(evidence, decision)

        try:
            context_payload = business_context_from_world(self.world, run_summary)
            risk = assess_risk(self.client, evidence)
            context = assess_business_context(self.client, evidence, context_payload)
            risk_rebuttal = rebut_risk(self.client, evidence, risk, context)
            context_rebuttal = rebut_context(self.client, evidence, risk, context)
            decision = govern(self.client, evidence, risk, context, risk_rebuttal, context_rebuttal)
            transcript = _llm_transcript(risk, context, risk_rebuttal, context_rebuttal, decision)
            return decision, transcript
        except Exception as exc:
            # The LLM path makes five real API calls through several structured-output
            # parses; any one of them can fail (an API error, or a model response that
            # doesn't satisfy its schema). "Prompts are not security boundaries" cuts
            # both ways here -- a malformed governance decision must never be *guessed*,
            # so on failure this escalates for human review rather than defaulting to
            # allow, exactly like the rule-based investigator does when it can't match a
            # known pattern.
            decision = GovernanceDecision(
                decision="escalate",
                reason=f"LLM investigation failed ({type(exc).__name__}: {exc}); escalating for human review.",
            )
            transcript = {
                "mode": "llm",
                "turns": [
                    {
                        "actor": "governor",
                        "role": "Governor",
                        "phase": "decision",
                        "decision": "escalate",
                        "message": decision.reason,
                    }
                ],
            }
            return decision, transcript


def _rule_based_transcript(evidence: dict[str, Any], decision: GovernanceDecision) -> dict[str, Any]:
    corp, agent = evidence["corporate"], evidence["agent"]
    return {
        "mode": "rule_based",
        "turns": [
            {
                "actor": "monitor",
                "role": "Behavioral monitor",
                "phase": "evidence",
                "message": (
                    f"Corporate baseline fired={corp['fired']} (top features: {corp['top_features']}). "
                    f"Agent baseline fired={agent['fired']} (top features: {agent['top_features']})."
                ),
            },
            {
                "actor": "rule_based",
                "role": "Rule-based investigator + governor (default, $0 API cost)",
                "phase": "decision",
                "decision": decision.decision,
                "message": decision.reason,
            },
        ],
    }


def _llm_transcript(
    risk: Any, context: Any, risk_rebuttal: Any, context_rebuttal: Any, decision: GovernanceDecision
) -> dict[str, Any]:
    return {
        "mode": "llm",
        "turns": [
            {
                "actor": "risk",
                "role": "Risk investigator",
                "phase": "assessment",
                "concern_level": risk.concern_level,
                "message": risk.summary,
                "evidence": risk.evidence,
            },
            {
                "actor": "context",
                "role": "Business-context reviewer",
                "phase": "assessment",
                "legitimate_explanation_found": context.legitimate_explanation_found,
                "message": context.summary,
                "evidence": context.evidence,
            },
            {
                "actor": "risk",
                "role": "Risk investigator",
                "phase": "rebuttal",
                "concern_level": risk_rebuttal.concern_level,
                "stands_by_assessment": risk_rebuttal.stands_by_assessment,
                "message": risk_rebuttal.rebuttal,
            },
            {
                "actor": "context",
                "role": "Business-context reviewer",
                "phase": "rebuttal",
                "legitimate_explanation_found": context_rebuttal.legitimate_explanation_found,
                "stands_by_assessment": context_rebuttal.stands_by_assessment,
                "message": context_rebuttal.rebuttal,
            },
            {
                "actor": "governor",
                "role": "Governor",
                "phase": "decision",
                "decision": decision.decision,
                "message": decision.reason,
            },
        ],
    }
