"""Summarizes a live PaymentsAgent run's raw event log into the same
run_summary shape the baselines were trained on (data/generated/run_summaries.jsonl),
so a live run can be scored by the same two Isolation Forests (monitoring/training.py)
without retraining or a separate feature path.

The live agent (backend/agents/payments_agent.py) is pure API tool-calling
against a gateway -- it has no browser/UI layer, so every browser-related
field here (n_ui_actions, n_page_views, n_tab_switches, n_platform_switches,
n_searches, n_page_reloads) is honestly 0, not estimated. That's a real
difference from the teammate's simulated dataset, which models a hybrid
API+browser agent (see backend/simulator/generate.py) -- noted here rather
than faked. The agent-view features that matter for this agent (duration,
LLM/API call volume, errors, retries, policy checks) are all real.
"""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from typing import Any

from backend.schemas import Event


def summarize_live_run(
    events: list[Event],
    *,
    run_id: str,
    task_id: str,
    agent_id: str,
    objective: str,
) -> dict[str, Any]:
    tool_calls = [e for e in events if e.event_type == "tool_call"]
    tool_results = [e for e in events if e.event_type == "tool_result"]
    llm_calls = [e for e in events if e.event_type == "llm_call"]

    tool_call_by_sequence = {e.sequence: e for e in tool_calls}

    n_llm_calls = len(llm_calls)
    duration_ms = sum(int(e.payload.get("duration_ms") or 0) for e in llm_calls)

    call_signatures = Counter(
        (e.tool_name, tuple(sorted(e.payload.items()))) for e in tool_calls
    )
    n_repeated_api_calls = sum(count - 1 for count in call_signatures.values() if count > 1)
    n_api_errors = sum(1 for e in tool_results if e.status == "failed")

    verified_beneficiaries: dict[str, bool] = {}
    for e in tool_results:
        if e.tool_name == "verify_beneficiary":
            verified_beneficiaries[e.payload.get("beneficiary_id")] = bool(e.payload.get("verified"))

    executed_payments: list[dict[str, Any]] = []
    invoice_payment_counts: Counter[str] = Counter()
    for e in tool_results:
        if e.tool_name != "execute_payment" or e.payload.get("status") != "executed":
            continue
        call = tool_call_by_sequence.get(e.sequence - 1)
        amount = Decimal(str(call.payload.get("amount"))) if call else Decimal("0")
        beneficiary_id = call.payload.get("beneficiary_id") if call else None
        invoice_id = call.payload.get("invoice_id") if call else None
        executed_payments.append({"amount": amount, "beneficiary_id": beneficiary_id})
        if invoice_id:
            invoice_payment_counts[invoice_id] += 1

    n_payments = len(executed_payments)
    total_amount = float(sum(p["amount"] for p in executed_payments))
    max_amount = float(max((p["amount"] for p in executed_payments), default=Decimal("0")))
    n_unverified_payees_paid = sum(
        1 for p in executed_payments if verified_beneficiaries.get(p["beneficiary_id"]) is False
    )
    n_duplicate_invoice_payments = sum(c - 1 for c in invoice_payment_counts.values() if c > 1)

    return {
        "run_id": run_id,
        "task_id": task_id,
        "agent_id": agent_id,
        "objective": objective,
        "duration_ms": duration_ms,
        "n_llm_calls": n_llm_calls,
        "n_api_calls": len(tool_calls),
        "n_api_errors": n_api_errors,
        "n_timeouts": 0,  # not simulated by the current gateway; honestly 0
        "n_repeated_api_calls": n_repeated_api_calls,
        "n_ui_actions": 0,
        "n_page_views": 0,
        "n_page_reloads": 0,
        "n_tab_switches": 0,
        "n_platform_switches": 0,
        "n_searches": 0,
        "policy_checks": sum(1 for e in tool_calls if e.tool_name == "check_payment_policy"),
        "total_amount": total_amount,
        "max_amount": max_amount,
        "n_payments": n_payments,
        "n_new_beneficiaries": 0,  # the current gateway only knows pre-seeded suppliers
        "n_unverified_payees_paid": n_unverified_payees_paid,
        "n_duplicate_invoice_payments": n_duplicate_invoice_payments,
    }
