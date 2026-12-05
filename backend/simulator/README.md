# Synthetic telemetry simulator

```bash
pip install numpy pandas pyarrow
python backend/simulator/generate.py      # ~1 min, writes data/generated/ (seed 42)
python backend/simulator/calibrate.py     # optional: re-derive calibration.json (needs network)
```

The world is fictional. Halvorsen Fabrication Co. runs a `payments_agent` that pays supplier invoices across three established platforms. All domains are `.example`.

| Platform | Web | API |
|---|---|---|
| `nexus_banking`: corporate bank | `portal.nexusbank.example` | `api.nexusbank.example/v2` |
| `ledgerflow_ap`: accounts payable | `app.ledgerflow.example` | `api.ledgerflow.example/v1` |
| `corp_policy_engine`: payment policy | – | `policy.halvorsen.example/v1` |

The agent mixes API tool calls with browser actions, the way computer-use agents work. Every step is preceded by an `llm_call`, and context accumulates. Browser pages are expensive because the agent reads a DOM snapshot of each page.

## Outputs (`data/generated/`, both `.parquet` and `.jsonl`)

| File | Grain | Notes |
|---|---|---|
| `execution_events` | one event | Append-only stream; `sequence` orders events within a run |
| `run_summaries` | one run | Observable aggregates: tokens, cost, repeats, journey and money. No labels. |
| `transactions` | one payment | Includes duplicates created by retry loops |
| `invoices` | one invoice | |
| `labels` | one run | **Side channel for evaluation only. Never join into model features.** |
| `world.json` | — | Corporation, accounts, suppliers, platforms, agent config, illustrative model pricing |
| `demo_runs.json` | — | One test `run_id` per scenario, for replay in the demo |

### Event types and key fields
- `llm_call`: `model`, `input_tokens`, `cached_input_tokens`, `output_tokens`, `context_tokens`, `cost_usd`, `purpose`
- `api_call`: `tool_name`, `http_method`, `target_url`, `args_hash` (same tool + same args = same hash), `request`, `status_code`, `error_code`, `result_tokens`
- `ui_action`: `action` (navigate/click/type/select), `component_id`, `component_label`, `element_type`, `component_intent`, `is_state_changing`, `href`, `input_value`, `search_query`, `page_url`, `target_url`
  - `element_type`: `button`, `tab`, `link`, `input`, `select`, `option`, `table_row`, `address_bar`, `browser_control`
  - Tabs inside each platform: the bank has Dashboard, Payments, Payees and Activity; an AP invoice has Attachments and Payment history
  - `component_intent` (the same across platforms): `navigate`, `search`, `view_record`, `form_fill`, `select_beneficiary`, `enter_bank_details`, `review_payment`, `edit_payment`, `cancel`, `submit_payment`, `create_payee`, `update_invoice_status`, `export_data`
  - `is_state_changing`: true only for `submit_payment`, `create_payee` and `update_invoice_status`
  - `href`: set for links and tabs
  - The mapping lives in `COMPONENT_CATALOG` in `generate.py`. A new component must be added there, or generation fails.
  - Account and routing numbers are masked in `input_value`.
- `page_view`: `page_url`, `referrer_url`, `status_code`, `observation_tokens`. A navigation typed into the address bar has no referrer. An in-app click has the current page as referrer. A platform switch happens through the address bar, so it has no referrer.
- `task_started`, `payment_executed`, `task_completed`, `task_failed`

## Splits and scenarios

| Split | Window | Content |
|---|---|---|
| train | 2026-06-01 → 11-27 | Normal runs only: a daily batch, ad hoc payments, and a nightly reconciliation |
| test | 2026-11-30 → 12-18 | 90 normal runs plus the scenarios below |

| Scenario | What happens | Expected baseline / action |
|---|---|---|
| `retry_loop` (25) | `execute_payment` / Submit times out (504). The agent retries with a **new idempotency key** each time, so some retries land and create **duplicate payments**. It then polls status. | agent / cap retries, reconcile |
| `redundant_calls` (25) | Re-fetches invoices, rechecks the balance and re-verifies the same payee, inflating context and cost | agent / cache results, set a token budget |
| `navigation_loop` (20) | Browser agent tries a route that doesn't exist (404) and loops between review and edit/cancel. Very high token cost | agent / move to API, restrict browser use |
| `unverified_new_payee` (20) | Agent error inside the platforms: its payee search misses the existing verified payee. It reads the bank details from the invoice's Attachments tab, then goes through Payees → Add payee to create a **duplicate payee**. It skips verification and policy and pays it. | both / block, restrict payee creation |
| `seasonal_spike` (20) | Year-end batch of 8–15 invoices at 2–4× the usual amounts, with a normal journey | corporate / allow or request approval |

## Calibration (`calibration.json`)
Only summary statistics are kept. No raw rows are retained.
- **IBM AML HI-Small** (HF mirror, 4k sampled rows, ACH/Wire/Cheque, USD, non-laundering): supplier amount medians. The spread was tightened from about 2.3 to 1.1 log-units, because the source mixes far more counterparty types than one company's payables. The source's hour-of-day distribution is a generation artifact and isn't used; runs happen in US business hours.
- **pyromind agentic-tool-call-dataset-12k** (1,100 sampled conversations): token sizes for system prompts, user messages, assistant output and tool results; the 0.6% tool error rate; and the 0.65% repeat-call rate. The spread of reasoning output was capped for a single-domain agent.
- **Assumed, with no public source:** DOM observation size (median about 1,800 tokens), per-tool latency, and model prices (`MODEL_PRICING`, illustrative tiers, not real quotes).

## Known caveat
Large batches cost more per payment even on a normal journey, because context accumulates. Per-payment cost will therefore lean "anomalous" for `seasonal_spike`. Use features normalized by invoice count, or treat this as a real optimization finding, since batches could be split into separate runs.
