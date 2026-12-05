"""Ties the behavioral monitor, investigation, and gateway into one governed
loop (AgentDrift_Plan.md §8-§9).

`client=None` (the default) uses the free deterministic investigator
(governance/rule_based.py) -- the whole loop runs with zero API spend.
Pass a live `Anthropic()` to use the real multi-agent investigation
(governance/investigation.py) instead; nothing else about the loop changes.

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
    govern,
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
        decision = self._investigate(evidence, run_summary, log)

        applied = self.gateway.apply(decision)
        log.log(
            "governance_decision",
            payload={
                "decision": decision.model_dump(),
                "configuration_version": applied.configuration_version,
                "corporate": corp_result,
                "agent": agent_result,
            },
        )

        return GovernedRunReport(
            run_id=run_id,
            corporate=corp_result,
            agent=agent_result,
            decision=decision,
            applied_config_version=applied.configuration_version,
        )

    def _investigate(self, evidence: dict[str, Any], run_summary: dict[str, Any], log: EventLogger) -> GovernanceDecision:
        if self.client is None:
            return rule_based.investigate(evidence, run_summary, self.world)

        context_payload = business_context_from_world(self.world, run_summary)
        risk = assess_risk(self.client, evidence)
        context = assess_business_context(self.client, evidence, context_payload)
        log.log("memory_retrieved", payload={"risk": risk.model_dump(), "context": context.model_dump()})
        return govern(self.client, evidence, risk, context)
