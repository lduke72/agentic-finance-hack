# AgentDrift

Lana Duke and Ellie Ouyang hackathon entry

An adaptive governance layer for autonomous financial agents. A tool-calling
`payments_agent` executes invoice payments against a mock banking/AP
platform; every run (replayed from synthetic data, or live) is scored
against two independent behavioral baselines, investigated, and governed by
a permission gateway that can narrow the agent's authority in real time.

See [AgentDrift_Plan.md](AgentDrift_Plan.md) for the full design doc
(problem statement, data model, architecture, demo scenarios, roadmap).

## How it fits together

```
PaymentsAgent  --events-->  EventSink (in-memory / broadcast SSE / MongoDB)
                                  |
                                  v
                      summarize_live_run (live run -> run_summary shape)
                                  |
                                  v
                 GovernanceOrchestrator.process_run(run_summary)
                        |                    |
             corporate IsolationForest   agent IsolationForest
                        |                    |
                        +---> evidence ------+
                                  |
                                  v
                  investigate (free rule-based, or 3-call LLM)
                                  |
                                  v
                      PermissionGateway.apply(decision)
                      (restrict / escalate / suspend / allow,
                       never above the agent's real ceiling)
```

- **Two baselines, not one.** A *corporate* `IsolationForest` flags unusual
  payment activity (amounts, new beneficiaries, duplicate invoices); an
  *agent* `IsolationForest` flags unusual agent execution behavior (LLM
  calls, retries, tool errors, UI thrashing), normalized per-payment where
  volume alone would otherwise create false positives. Both are trained
  only on labeled-normal runs and calibrated to a named false-positive
  budget (3%), not sklearn's `contamination="auto"`.
- **Investigation is pluggable.** The default is a free, deterministic
  rule-based investigator (`backend/governance/rule_based.py`, zero API
  cost). Passing a real `Anthropic` client swaps in a 3-call structured-
  output LLM investigation (risk assessment -> business context ->
  governance decision) instead — same interface, no other code changes.
- **The gateway only narrows authority.** `PermissionGateway` can restrict,
  escalate (pause for human review), or suspend an agent's configuration,
  but can never grant more than the agent's real ceiling. `recover()` is
  the only way back to full authority.

## Example: one governed run

Walk through the `unverified_new_payee` demo scenario (`run_00480`) end to
end:

1. **Agent runs the task.** `PaymentsAgent` pays an invoice via tool calls
   (`get_pending_invoices` -> `verify_beneficiary` -> `check_balance` ->
   `check_payment_policy` -> `execute_payment`) against `MockGateway`,
   logging every call as an `Event`. In this run the beneficiary is new and
   gets paid without being verified first.
2. **Events become a run summary.** `summarize_live_run` folds the raw
   event stream into the same shape the baselines were trained on:
   `n_payments`, `total_amount`, `n_new_beneficiaries=1`,
   `n_unverified_payees_paid=1`, LLM-call/tool-error counts, etc.
3. **Two baselines score it.** The *corporate* `IsolationForest` fires
   (new, unverified beneficiary is well outside normal payment behavior);
   the *agent* `IsolationForest` does not (the execution pattern itself —
   call counts, retries, UI actions — looked ordinary).
4. **Investigation.** With `corp_fired=True, agent_fired=False`, the
   rule-based investigator (or the 3-call LLM debate in the same shape)
   sees `n_unverified_payees_paid > 0` and returns:
   `decision="restrict", config_patch={"verification_requirements": ["verify_beneficiary"]}`.
5. **The gateway narrows authority.** `PermissionGateway.apply()` adds
   `verify_beneficiary` to the agent's required verification steps and
   bumps `configuration_version` — it can only narrow relative to the
   agent's current config, never exceed its `ceiling`.
6. **It's logged and visible.** A `governance_decision` event (evidence +
   investigator transcript + the enforced config) streams over
   `/events/stream` and shows up live in the frontend's governance feed.

Every subsequent run from this agent must now verify a beneficiary before
paying it — until an operator calls `gateway.recover()` to restore full
authority.

## Repo layout

```
backend/
  agents/          PaymentsAgent, tool schemas, MockGateway, event sinks
  monitoring/       baselines, feature engineering, live-run summarizer
  governance/       permission gateway, rule-based + LLM investigation
  analysis/         baseline differentiation / accuracy report
  simulator/        synthetic data generator (see simulator/README.md)
  orchestrator.py   ties monitor -> investigate -> gateway together
  main.py           FastAPI app (SSE event stream + demo/live run endpoints)
  static/           minimal vanilla-JS fallback UI
frontend/          React + Vite + TypeScript + Tailwind command center
data/generated/    synthetic dataset (run summaries, events, labels, world.json)
tests/             pytest suite
AgentDrift_Plan.md  full design doc
```

## Setup

Backend (Python 3.10+, isolated virtualenv recommended):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env   # fill in ANTHROPIC_API_KEY to enable live agent runs / LLM investigation
```

Frontend (Node 20+):

```bash
cd frontend
npm install
```

## Running it

```bash
# backend — http://127.0.0.1:8000
source .venv/bin/activate
uvicorn backend.main:app --reload

# frontend — http://localhost:5173
cd frontend
npm run dev
```

By default the backend uses the free rule-based investigator and an
in-memory/broadcast event sink (no API key or database needed). Set
`GOVERNANCE_USE_LLM=true` (with `ANTHROPIC_API_KEY` set) to use the real LLM
investigation pipeline, and `MONGODB_URI` to also persist every event to
MongoDB — a missing/unreachable database is logged and skipped, never
fatal to startup.

Open the frontend to pick a demo scenario (replays a labeled run from
`data/generated/` through the governance loop) or trigger a live agent run
(a real Claude API call against the mock banking gateway — this costs real
API spend). Without the frontend running, `backend/static/index.html` is
served at `/` as a minimal fallback, and the same endpoints are reachable
directly (`/demo-runs`, `POST /demo-runs/{name}/process`, `POST /live/run`,
`/events/stream`, `/state`, `/reset`).

## Tests

```bash
source .venv/bin/activate
pytest
```

31 tests cover the mock gateway, payments agent, permission gateway,
investigation (stubbed client), orchestrator, and the live-run summarizer.

## Data

`data/generated/` holds the synthetic dataset (events, run summaries,
transactions, invoices, labels, `world.json`) that the baselines are
trained and evaluated against, plus `demo_runs.json` mapping each named
demo scenario to a `run_id`. See
[backend/simulator/README.md](backend/simulator/README.md) for how it was
generated and what each scenario represents. Baseline accuracy against
held-out labeled runs is reported by
`backend/analysis/baseline_differentiation.py`.
