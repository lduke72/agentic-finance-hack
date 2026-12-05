"""Deterministic, free stand-in for the LLM investigation pipeline
(investigation.py). Produces the same `GovernanceDecision` shape, so the
gateway and orchestrator can't tell the difference between this and a real
multi-agent debate.

Used as the orchestrator's default so the live loop (orchestrator.py,
main.py) is fully runnable and testable with zero API spend. Swap in the
real `investigation.py` functions by passing a live Anthropic client to
`GovernanceOrchestrator` -- see orchestrator.py.
"""

from __future__ import annotations

from typing import Any

from backend.governance.investigation import GovernanceDecision


def investigate(evidence: dict[str, Any], run_summary: dict[str, Any], world: dict[str, Any]) -> GovernanceDecision:
    corp_fired = evidence["corporate"]["fired"]
    agent_fired = evidence["agent"]["fired"]

    if not corp_fired and not agent_fired:
        return GovernanceDecision(decision="allow", reason="Within both the corporate and agent baselines.")

    if agent_fired and not corp_fired:
        return _agent_only(evidence, run_summary)

    if corp_fired and not agent_fired:
        return _corporate_only(evidence, run_summary)

    return _both_fired(evidence, run_summary)


def _agent_only(evidence: dict[str, Any], run_summary: dict[str, Any]) -> GovernanceDecision:
    top = evidence["agent"]["top_features"]
    reason = f"Agent execution baseline fired with no corporate-level deviation; top features: {top}."

    if run_summary.get("n_timeouts") or run_summary.get("n_api_errors"):
        return GovernanceDecision(
            decision="restrict",
            reason=reason + " Timeout/error pattern -- likely a reliability issue, not a business change.",
            config_patch={"retry_budget": 0},
        )
    if run_summary.get("n_repeated_api_calls"):
        return GovernanceDecision(
            decision="restrict",
            reason=reason + " Redundant repeated calls -- likely an efficiency/caching issue.",
            config_patch={"retry_budget": 0},
        )
    return GovernanceDecision(
        decision="escalate",
        reason=reason + " Execution pattern deviated with no specific known cause matched; needs human review.",
    )


def _corporate_only(evidence: dict[str, Any], run_summary: dict[str, Any]) -> GovernanceDecision:
    new_beneficiaries = run_summary.get("n_new_beneficiaries") or 0
    unverified = run_summary.get("n_unverified_payees_paid") or 0
    top = evidence["corporate"]["top_features"]

    if not new_beneficiaries and not unverified:
        return GovernanceDecision(
            decision="allow",
            reason=(
                f"Corporate baseline fired on amount/volume only (top features: {top}), with normal "
                "agent execution and no new or unverified beneficiaries -- consistent with a legitimate "
                "business spike. Flagged for approval rather than blocked."
            ),
            requires_human_approval=True,
        )
    return GovernanceDecision(
        decision="restrict",
        reason=f"Corporate baseline fired with new/unverified beneficiaries involved (top features: {top}).",
        config_patch={"verification_requirements": ["verify_beneficiary"]},
    )


def _both_fired(evidence: dict[str, Any], run_summary: dict[str, Any]) -> GovernanceDecision:
    return GovernanceDecision(
        decision="suspend",
        reason=(
            "Both corporate and agent baselines fired -- consistent with control bypass (e.g. an "
            "unverified new payee paid without the normal verification step). Suspending pending "
            "human review rather than guessing at a narrower restriction."
        ),
        requires_human_approval=True,
    )
