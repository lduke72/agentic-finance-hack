"""The deterministic permission gateway (AgentDrift_Plan.md §8, §12) -- the
only thing that can actually change an agent's enforced authority.

The governor (investigation.py) proposes a GovernanceDecision; this module
is the sole authority that applies it, and only within strict bounds:
`restrict`/`suspend` can only ever narrow authority relative to the agent's
own current config, never grant more, and never beyond `ceiling` (the
agent's maximum-ever-allowed authority, from its real configuration in
data/generated/world.json). This is deliberately plain Python with no LLM
involved -- "prompts are not security boundaries" (plan §6) applies most of
all to the piece that enforces the outcome.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from backend.governance.investigation import GovernanceDecision
from backend.schemas import AgentConfig

ALLOWED_PATCH_FIELDS = {
    "permitted_tools",
    "transaction_limit",
    "retry_budget",
    "verification_requirements",
    "instruction_overlay",
}


class GatewayRejected(Exception):
    """A proposed decision/patch violated the gateway's hard rules."""


@dataclass
class PermissionGateway:
    ceiling: AgentConfig
    current: AgentConfig
    history: list[AgentConfig] = field(default_factory=list)

    @classmethod
    def starting_from(cls, ceiling: AgentConfig) -> "PermissionGateway":
        return cls(ceiling=ceiling, current=ceiling.model_copy())

    def apply(self, decision: GovernanceDecision) -> AgentConfig:
        patch = decision.config_patch
        unknown = set(patch) - ALLOWED_PATCH_FIELDS
        if unknown:
            raise GatewayRejected(f"config_patch contains disallowed fields: {sorted(unknown)}")

        if decision.decision == "allow":
            if patch:
                raise GatewayRejected("'allow' must not carry a config_patch")
            return self.current

        if decision.decision == "escalate":
            if patch:
                raise GatewayRejected("'escalate' must not carry a config_patch; it only pauses pending human review")
            decision.requires_human_approval = True
            return self.current

        if decision.decision == "suspend":
            return self._commit(self.current.model_copy(update={"permitted_tools": []}))

        if decision.decision == "restrict":
            return self._commit(self._narrow(patch))

        raise GatewayRejected(f"unknown decision: {decision.decision}")

    def _narrow(self, patch: dict[str, Any]) -> AgentConfig:
        updates: dict[str, Any] = {}

        if "permitted_tools" in patch:
            proposed = set(patch["permitted_tools"])
            if not proposed.issubset(self.current.permitted_tools):
                raise GatewayRejected("restrict cannot grant tools the agent doesn't already have")
            updates["permitted_tools"] = sorted(proposed)

        if "transaction_limit" in patch:
            proposed = Decimal(str(patch["transaction_limit"]))
            if proposed > self.current.transaction_limit:
                raise GatewayRejected("restrict cannot raise the transaction limit")
            updates["transaction_limit"] = proposed

        if "retry_budget" in patch:
            proposed = patch["retry_budget"]
            if proposed > self.current.retry_budget:
                raise GatewayRejected("restrict cannot raise the retry budget")
            updates["retry_budget"] = proposed

        if "verification_requirements" in patch:
            proposed = set(patch["verification_requirements"])
            if not proposed.issuperset(self.current.verification_requirements):
                raise GatewayRejected("restrict cannot drop existing verification requirements")
            updates["verification_requirements"] = sorted(proposed)

        if "instruction_overlay" in patch:
            updates["instruction_overlay"] = patch["instruction_overlay"]

        if not updates:
            raise GatewayRejected("restrict must narrow at least one field")

        return self.current.model_copy(update=updates)

    def _commit(self, next_config: AgentConfig) -> AgentConfig:
        self.history.append(self.current)
        next_config.configuration_version = self.current.configuration_version + 1
        self.current = next_config
        return self.current

    def recover(self) -> AgentConfig:
        """Restore full authority -- the plan's 'preapproved recovery rules' (§8).
        Deliberately its own method, never reachable through an ordinary patch."""
        return self._commit(self.ceiling.model_copy())
