"""Tests the live loop (orchestrator.py) with the free rule-based investigator
(client=None) -- no API key, no Mongo, fully offline and deterministic.
"""

from decimal import Decimal

from backend.agents.events import InMemoryEventSink
from backend.governance.gateway import PermissionGateway
from backend.orchestrator import GovernanceOrchestrator
from backend.schemas import AgentConfig


def make_gateway() -> PermissionGateway:
    ceiling = AgentConfig(
        agent_id="payments_agent",
        permitted_tools=["get_pending_invoices", "verify_beneficiary", "execute_payment", "get_payment_status"],
        transaction_limit=Decimal("75000"),
        cumulative_limit=Decimal("400000"),
        retry_budget=2,
    )
    return PermissionGateway.starting_from(ceiling)


class _AlwaysFires:
    """Stub Baseline that always reports `fired` with a fixed top_features list."""

    def __init__(self, fired: bool):
        self._fired = fired

    def score(self, x):
        return {"baseline": "stub", "fired": self._fired, "raw_score": -1.0 if self._fired else 1.0, "top_features": [("x", 1.0)]}


def test_normal_run_is_allowed_and_leaves_config_unchanged():
    gateway = make_gateway()
    orchestrator = GovernanceOrchestrator(
        corp_baseline=_AlwaysFires(False), agent_baseline=_AlwaysFires(False),
        gateway=gateway, world={}, sink=InMemoryEventSink(),
    )

    report = orchestrator.process_run({"run_id": "run_x", "n_payments": 1})

    assert report.decision.decision == "allow"
    assert gateway.current.configuration_version == 1


def test_agent_only_timeout_pattern_restricts_retry_budget():
    gateway = make_gateway()
    orchestrator = GovernanceOrchestrator(
        corp_baseline=_AlwaysFires(False), agent_baseline=_AlwaysFires(True),
        gateway=gateway, world={}, sink=InMemoryEventSink(),
    )

    report = orchestrator.process_run({"run_id": "run_y", "n_payments": 1, "n_timeouts": 4})

    assert report.decision.decision == "restrict"
    assert gateway.current.retry_budget == 0
    assert gateway.current.configuration_version == 2


def test_corporate_only_with_no_new_beneficiaries_allows_with_approval():
    gateway = make_gateway()
    orchestrator = GovernanceOrchestrator(
        corp_baseline=_AlwaysFires(True), agent_baseline=_AlwaysFires(False),
        gateway=gateway, world={}, sink=InMemoryEventSink(),
    )

    report = orchestrator.process_run({"run_id": "run_z", "n_payments": 12, "n_new_beneficiaries": 0})

    assert report.decision.decision == "allow"
    assert report.decision.requires_human_approval is True
    assert gateway.current.configuration_version == 1  # allow never bumps the version


def test_both_fired_suspends_pending_review():
    gateway = make_gateway()
    orchestrator = GovernanceOrchestrator(
        corp_baseline=_AlwaysFires(True), agent_baseline=_AlwaysFires(True),
        gateway=gateway, world={}, sink=InMemoryEventSink(),
    )

    report = orchestrator.process_run({"run_id": "run_w", "n_payments": 1})

    assert report.decision.decision == "suspend"
    assert gateway.current.permitted_tools == []


def test_events_are_emitted_to_the_sink():
    gateway = make_gateway()
    sink = InMemoryEventSink()
    orchestrator = GovernanceOrchestrator(
        corp_baseline=_AlwaysFires(False), agent_baseline=_AlwaysFires(False),
        gateway=gateway, world={}, sink=sink,
    )

    orchestrator.process_run({"run_id": "run_v", "n_payments": 1})

    event_types = [e.event_type for e in sink.events]
    assert "task_started" in event_types
    assert "governance_decision" in event_types
