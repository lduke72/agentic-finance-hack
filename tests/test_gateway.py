from decimal import Decimal

import pytest

from backend.governance.gateway import GatewayRejected, PermissionGateway
from backend.governance.investigation import GovernanceDecision
from backend.schemas import AgentConfig


def make_ceiling() -> AgentConfig:
    return AgentConfig(
        agent_id="payments_agent",
        permitted_tools=["get_pending_invoices", "verify_beneficiary", "execute_payment"],
        transaction_limit=Decimal("75000"),
        cumulative_limit=Decimal("400000"),
        retry_budget=2,
        verification_requirements=[],
    )


def test_allow_is_a_no_op():
    gateway = PermissionGateway.starting_from(make_ceiling())
    decision = GovernanceDecision(decision="allow", reason="within policy")

    result = gateway.apply(decision)

    assert result == gateway.ceiling
    assert gateway.current.configuration_version == 1


def test_restrict_narrows_transaction_limit():
    gateway = PermissionGateway.starting_from(make_ceiling())
    decision = GovernanceDecision(
        decision="restrict", reason="unusual amount", config_patch={"transaction_limit": "1000"}
    )

    result = gateway.apply(decision)

    assert result.transaction_limit == Decimal("1000")
    assert result.configuration_version == 2
    assert gateway.history[-1].transaction_limit == Decimal("75000")


def test_restrict_cannot_raise_transaction_limit():
    gateway = PermissionGateway.starting_from(make_ceiling())
    decision = GovernanceDecision(
        decision="restrict", reason="trying to escape", config_patch={"transaction_limit": "999999"}
    )

    with pytest.raises(GatewayRejected, match="cannot raise the transaction limit"):
        gateway.apply(decision)


def test_restrict_cannot_grant_new_tools():
    gateway = PermissionGateway.starting_from(make_ceiling())
    decision = GovernanceDecision(
        decision="restrict", reason="sneaky", config_patch={"permitted_tools": ["execute_payment", "wire_transfer"]}
    )

    with pytest.raises(GatewayRejected, match="cannot grant tools"):
        gateway.apply(decision)


def test_restrict_cannot_drop_verification_requirements():
    ceiling = make_ceiling()
    gateway = PermissionGateway.starting_from(ceiling)
    gateway.apply(GovernanceDecision(
        decision="restrict", reason="add verification", config_patch={"verification_requirements": ["dual_approval"]}
    ))

    with pytest.raises(GatewayRejected, match="cannot drop existing verification"):
        gateway.apply(GovernanceDecision(decision="restrict", reason="relax", config_patch={"verification_requirements": []}))


def test_restrict_rejects_disallowed_fields():
    gateway = PermissionGateway.starting_from(make_ceiling())
    decision = GovernanceDecision(decision="restrict", reason="bad", config_patch={"cumulative_limit": "1"})

    with pytest.raises(GatewayRejected, match="disallowed fields"):
        gateway.apply(decision)


def test_suspend_clears_all_tools():
    gateway = PermissionGateway.starting_from(make_ceiling())
    decision = GovernanceDecision(decision="suspend", reason="compromise suspected")

    result = gateway.apply(decision)

    assert result.permitted_tools == []
    assert result.configuration_version == 2


def test_escalate_pauses_without_changing_authority():
    gateway = PermissionGateway.starting_from(make_ceiling())
    decision = GovernanceDecision(decision="escalate", reason="needs human review")

    result = gateway.apply(decision)

    assert result == gateway.ceiling  # unchanged
    assert decision.requires_human_approval is True
    assert gateway.current.configuration_version == 1  # no version bump; nothing was applied


def test_escalate_rejects_a_config_patch():
    gateway = PermissionGateway.starting_from(make_ceiling())
    decision = GovernanceDecision(decision="escalate", reason="bad", config_patch={"retry_budget": 0})

    with pytest.raises(GatewayRejected, match="escalate"):
        gateway.apply(decision)


def test_recover_restores_the_ceiling_after_a_suspend():
    gateway = PermissionGateway.starting_from(make_ceiling())
    gateway.apply(GovernanceDecision(decision="suspend", reason="compromise suspected"))
    assert gateway.current.permitted_tools == []

    restored = gateway.recover()

    assert restored.permitted_tools == gateway.ceiling.permitted_tools
    assert restored.configuration_version == 3
