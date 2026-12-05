"""Feature extraction for the two behavioral baselines (AgentDrift_Plan.md §7),
built against the real generated dataset's per-run summary
(data/generated/run_summaries.jsonl) rather than raw events -- the summary
is already the aggregated shape both baselines need.

Key modeling choice, visible in `agent_feature_vector`: fields that measurably
scale with how many payments a task processes are normalized per-payment
before scoring, and fields that don't are left as raw counts. Which fields
scale was checked empirically against the 470 labeled normal training runs
(correlation with n_payments), not assumed:

  duration_ms, n_llm_calls, n_api_calls, n_ui_actions, n_page_views,
  policy_checks, n_tab_switches, n_platform_switches, n_searches
      -> correlation with n_payments from +0.5 to +0.6 (or obviously
         proportional, like duration/llm_calls) -> normalized per payment.

  n_api_errors, n_timeouts, n_repeated_api_calls, n_page_reloads
      -> correlation ~+0.17 or undefined (near-zero in normal data) ->
         left as raw counts; these are rare malfunction indicators, not
         throughput measures, and normalizing a near-always-zero count
         by payment volume would just make genuine spikes harder to see.

Without this, a task that legitimately processes many payments in one run
(the `seasonal_spike` scenario) looks execution-anomalous purely because it
did more work -- which made the agent baseline fire for a case the
dataset's own label says should be corporate-only, before this fix. See
backend/analysis/baseline_differentiation.py for the before/after.
"""

from __future__ import annotations

CORPORATE_FEATURE_NAMES = [
    "total_amount",
    "max_amount",
    "n_payments",
    "n_new_beneficiaries",
    "n_unverified_payees_paid",
    "n_duplicate_invoice_payments",
]

AGENT_FEATURE_NAMES = [
    "duration_per_payment",
    "llm_calls_per_payment",
    "api_calls_per_payment",
    "ui_actions_per_payment",
    "page_views_per_payment",
    "policy_checks_per_payment",
    "tab_switches_per_payment",
    "platform_switches_per_payment",
    "searches_per_payment",
    "n_api_errors",
    "n_timeouts",
    "n_repeated_api_calls",
    "n_page_reloads",
]

_AGENT_PER_PAYMENT_SOURCE = {
    "duration_per_payment": "duration_ms",
    "llm_calls_per_payment": "n_llm_calls",
    "api_calls_per_payment": "n_api_calls",
    "ui_actions_per_payment": "n_ui_actions",
    "page_views_per_payment": "n_page_views",
    "policy_checks_per_payment": "policy_checks",
    "tab_switches_per_payment": "n_tab_switches",
    "platform_switches_per_payment": "n_platform_switches",
    "searches_per_payment": "n_searches",
}

_AGENT_RAW_COUNT_FIELDS = [
    "n_api_errors",
    "n_timeouts",
    "n_repeated_api_calls",
    "n_page_reloads",
]


def _num(row: dict, key: str) -> float:
    value = row.get(key)
    return float(value) if value is not None else 0.0


def corporate_feature_vector(row: dict) -> list[float]:
    return [_num(row, name) for name in CORPORATE_FEATURE_NAMES]


def agent_feature_vector(row: dict) -> list[float]:
    n_payments = max(_num(row, "n_payments"), 1.0)
    per_payment = {
        feature_name: _num(row, source_field) / n_payments
        for feature_name, source_field in _AGENT_PER_PAYMENT_SOURCE.items()
    }
    raw = {name: _num(row, name) for name in _AGENT_RAW_COUNT_FIELDS}
    combined = {**per_payment, **raw}
    return [combined[name] for name in AGENT_FEATURE_NAMES]
