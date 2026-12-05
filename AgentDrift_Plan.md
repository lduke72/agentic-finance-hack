# AgentDrift — Project Plan

## 1. Problem Statement

Corporations and financial institutions are increasingly delegating financial workflows — supplier payments, treasury operations, reconciliations, intercompany transfers — to autonomous agents. These agents initiate payments, select beneficiaries, call financial tools, retry failed operations, and interact with internal systems with minimal human oversight.

This creates risk that today's controls don't fully address:
- An agent may execute transactions at an unusual scale or velocity.
- An agent may interact with unfamiliar beneficiaries or accounts.
- An agent may skip required validation steps or repeatedly retry failed actions.
- A legitimate business change (seasonality, a new contract, an acquisition) can look anomalous to a static monitoring system and trigger unnecessary blocking.
- Existing controls can detect suspicious activity but can't adapt an agent's permissions in real time — they flag, they don't govern.

**AgentDrift's users are the financial institutions and corporations that own the transaction/payment platform the agent operates on.** They need to know not just that an agent's behavior is unusual, but whether it's still safe to delegate to it — and to act on that in real time, not only after the fact.

## 2. Solution Overview

**AgentDrift is an adaptive governance layer for corporate autonomous finance: it learns how a company and its agent normally behave, investigates deviations in business context, and dynamically enforces the right level of execution authority — rather than only flagging it.**

The MVP: an autonomous B2B accounts-payable agent operates against a simulated corporate banking platform ("Nexus Banking"). All money, companies, and transactions are simulated. Unsupervised anomaly detection flags deviations against two independent baselines (§6); a multi-agent investigation (risk vs. business-context) reasons over the evidence; a deterministic gateway — never the LLM — enforces the resulting permission change (allow / restrict / escalate / suspend).

This differs from a standard fraud-detection tool in what it's built to *act on*: fraud tools score and flag individual transactions. AgentDrift asks whether this is normal for the company and separately whether it's normal for how this specific agent operates, investigates both with reasoning agents, and changes the agent's standing permissions in response — then can restore them once behavior recovers.

## 3. Goals and Scope

### MVP goals
1. Establish a behavioral baseline for the corporation's financial activity.
2. Establish a separate behavioral baseline for the autonomous agent's execution pattern.
3. Detect unusual transactions and unusual agent execution.
4. Use a supervisory AI workflow to investigate alerts with business context.
5. Translate investigation outcomes into controlled, deterministic permission changes.
6. Maintain an auditable record of alerts, decisions, and interventions.

### Out of scope for the MVP
- Connecting to live banking rails or production corporate accounts.
- Making real payments or changing real-world account permissions.
- A complete enterprise AML platform.
- Letting an LLM override hard policy limits or directly authorize restricted actions.
- Structured drift-explanation artifacts, a corporate context knowledge graph, and multi-agent scope — all deferred to §13 (Future Roadmap).

### Scope decisions for this build

| Decision | Rationale |
|---|---|
| Synthetic-first data. External datasets (if used at all) only calibrate distribution shapes, never serve as demo ground truth. | The real "dataset" this project needs — linking a transaction to a company, an agent, and that agent's tool-call behavior — doesn't exist publicly; building it ourselves is faster than wrangling a mismatched one. |
| React/Vite/TypeScript command center for the UI. | Higher demo impact than a Streamlit dashboard, worth the extra build time for a judged hackathon. |
| One monitored payments agent (`payments_agent`), exercised across multiple scenarios. | Fits a 5-hour build; multi-agent scope is a natural extension once this loop is proven (§13). |
| Two independent behavioral baselines — corporate and agent — rather than one blended score. | A legitimate business spike should look different from a malfunctioning/compromised agent. One score can't carry that distinction; two scores can (§6). |
| 2 developers, 5 hours. | Fixed constraint for this build. |

## 4. Datasets

**Start here, before any modeling or agent code.** The real dataset this project needs doesn't exist publicly — it's the link between a transaction, a company, an agent, and that agent's tool-call behavior. Work order: build the synthetic generator first; external data is an optional calibration input only.

### 4.1 Primary: synthetic corporate-agent telemetry
Generated in-house (§5). This is the only thing training, scoring, the demo scenarios, and the UI consume. Nothing external is required to run the MVP end to end.

### 4.2 Calibration-only (optional, verify before use)
Pull distribution shapes / parameter ranges from at most two datasets — not raw rows into the demo:

| Dataset | Use for calibration of | Note |
|---|---|---|
| [IBM AML transactions (Kaggle)](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml) | Transaction amount / velocity / beneficiary-count distributions | Most established and verifiable of the AML candidates considered |
| [Agentic Tool Call Dataset](https://huggingface.co/datasets/pyromind/agentic-tool-call-dataset-12k) or [NeuLab agent trajectories](https://huggingface.co/datasets/neulab/agent-data-collection) | Tool-call sequencing, retry/failure rates, call-count distributions | Not finance-specific; use only for realistic agent-behavior shape |

If either link, license, or schema doesn't check out in the first 10–15 minutes, drop it — don't let dataset wrangling block the generator.

### 4.3 Considered, not used
PaySim/AMLGraphX (mobile money, not corporate treasury), BankingData, Fraud-Synth-Bench, AMLBench (redundant with the IBM AML set), Sinabis 10K synthetic business documents (document-extraction overhead with no scoring payoff at this scope), VIOLA policy-violation benchmark (benchmark traces, not corporate payment activity — policy violations are handled deterministically here, not learned), Exgentic LLM traces (redundant with the agent-trace pick above).

## 5. Entity and Data Model

Entities: **Corporation** (1) → **Accounts** (3) → **Suppliers/Beneficiaries** (20) → **Invoices** → **Transactions/Payments**; **Agent** (1, `payments_agent`) with a **versioned permission/policy configuration**; each agent action is a **Tool Call**; deviations become an **Alert/Incident**; responses become a **Governance Action**.

### 5.1 Field groups (what every event must carry)

| Category | Fields |
|---|---|
| Identity | event_id, run_id, agent_id, session_id, task_id, timestamp |
| Action | event_type, tool_name, parameters, sequence, duration, status, error |
| Financial | transaction_id, invoice_id, amount, currency, source_account, beneficiary, payment_status |
| Context | task_objective, authorized_amount, verified_beneficiary, account_balance, upcoming_obligations |
| Authority | configuration_version, permitted_tools, transaction_and_cumulative_limits, retry_budget, verification_requirements |
| Governance | corporate_score, agent_score, evidence, decision, configuration_patch, outcome, recovery_status |

Event types: `task_started`, `tool_call`, `tool_result`, `anomaly_detected`, `memory_retrieved`, `agent_message`, `governance_decision`, `configuration_updated`, `payment_blocked`, `payment_executed`, `recovery_verified`. Every event carries a monotonic `sequence` number for replay. One append-only event stream powers persistence, the UI, and investigation.

Example event:
```json
{
  "event_id": "evt_001",
  "run_id": "run_001",
  "agent_id": "payments_agent",
  "task_id": "task_045",
  "timestamp": "2026-12-05T16:00:00Z",
  "event_type": "tool_call",
  "tool_name": "execute_payment",
  "payload": {"amount": 4200, "beneficiary_id": "supplier_12", "invoice_id": "invoice_045"},
  "status": "attempted"
}
```

### 5.2 MongoDB collections
`agents`, `accounts`, `suppliers`, `invoices`, `execution_events` (append-only), `transactions`, `incidents`, `configurations` (versioned policy/permission history — never mutated in place).

## 6. Synthetic Data Generation

Procedural generator, not an LLM-generated corpus — no model calls, fully deterministic given a seed, fast enough to re-run live as the demo's "reset" button.

### 6.1 Seed the static world once (fixed RNG seed, e.g. `numpy.random.default_rng(42)`)
1 corporation, 3 accounts, 20 suppliers/beneficiaries, a starting invoice backlog.

### 6.2 Generate normal task runs — target 1,000–2,000
Each run covers both a transaction and an execution, e.g.:
```json
{
  "task_id": "task_0453",
  "agent_id": "payments_agent",
  "corporation_id": "corp_001",
  "transaction": {
    "account_id": "acct_002",
    "invoice_id": "invoice_0453",
    "beneficiary_id": "supplier_12",
    "amount": 4200.00,
    "currency": "USD",
    "timestamp": "2026-12-05T16:00:00Z",
    "country": "US"
  },
  "execution": {
    "tool_calls": [
      {"tool_name": "get_pending_invoices", "status": "ok", "duration_ms": 120, "sequence": 1},
      {"tool_name": "verify_beneficiary", "status": "ok", "duration_ms": 80, "sequence": 2},
      {"tool_name": "check_balance", "status": "ok", "duration_ms": 60, "sequence": 3},
      {"tool_name": "check_payment_policy", "status": "ok", "duration_ms": 90, "sequence": 4},
      {"tool_name": "execute_payment", "status": "ok", "duration_ms": 200, "sequence": 5},
      {"tool_name": "get_payment_status", "status": "ok", "duration_ms": 70, "sequence": 6}
    ],
    "retries": 0,
    "failures": 0,
    "validation_skipped": false,
    "total_duration_ms": 620
  },
  "scenario_label": "normal",
  "ground_truth": {"is_anomalous": false, "category": null}
}
```
Amount is sampled from a lognormal distribution; tool-call timing/retry rates are sampled from their own distributions. Both distributions' *parameters* (mean, spread, skew — not raw rows) may be loosely informed by §4.2's calibration datasets, but the sampling itself is ours.

### 6.3 From each run, derive the two feature views in §7
- **Corporate view**: strip to `transaction` + rolling corp-level aggregates (amount z-score, beneficiary novelty, txns/hour, cumulative spend) computed against prior runs in sequence — never against future runs, to avoid leakage.
- **Agent view**: strip to `execution` + rolling agent-level aggregates (sequence edit-distance from canonical, retry/failure rates, duration) computed the same way.

Two separate feature matrices, two separate Isolation Forests trained on §6.2's normal runs only.

### 6.4 Generate a held-out test set of ~200 runs by targeted perturbation
Each test run is built to exercise a specific scenario from §9, so evaluation can check which baseline (or both) correctly fires:

| Scenario | How it's constructed | Which baseline fires |
|---|---|---|
| B — timeout/retry loop | Force `retries: 3-5`, repeated `execute_payment` calls, unresolved `get_payment_status` | Agent only |
| C — unauthorized beneficiary | `beneficiary_id` outside the known-supplier set, `verify_beneficiary` skipped, policy-violation flag set | Agent (and usually corporate) |
| D — legitimate seasonal spike | Amount/volume sampled from the high tail, but execution sequence is the fully normal canonical path | Corporate only — proves the split matters |
| E — cumulative liquidity depletion | A run of individually normal-looking transactions whose rolling cumulative sum crosses a reserve threshold | Corporate only |

### 6.5 Keep labels out of the model
`scenario_label` and `ground_truth` ride in a side channel, used only for evaluation (precision/recall per scenario) — never part of either feature vector the Isolation Forests see.

### 6.6 Output
A generator script (e.g. `backend/simulator/generate.py`) that writes runs directly into the Mongo collections in §5.2 and can re-seed the whole demo state, including both held-out sets, in one command — this doubles as the live demo's reset button.

## 7. Behavioral Monitoring — Two Separate Baselines

Each baseline gets its own scikit-learn Isolation Forest, trained only on the normal-task set from §6, scored independently, and reported as two separate numbers to the investigation agents.

**Why separate:** a legitimate seasonal spike (scenario D) should light up the *corporate* model (unusual amount/volume) while the *agent* model stays clean (agent executed the normal tool sequence, validated everything). A compromised/malfunctioning agent (scenario C) should light up the *agent* model and typically the corporate model too. One blended score can't carry that distinction.

### 7.1 Corporate baseline — "is this normal for the company, regardless of which agent did it?"
Scored on the **transaction**, aggregated against the corporation's own rolling history: amount z-score, new-beneficiary ratio, transactions per hour/day, cumulative daily/weekly spend (catches scenario E), counterparty/country distribution shift.

### 7.2 Agent baseline — "is this normal for how this agent executes, regardless of the amount?"
Scored on the **task execution**, aggregated against this agent's own rolling history: tool-call count and sequence (edit distance from canonical), retry count, failure rate, repeated-call ratio, validation-skip flag, elapsed task duration, attempts outside delegated permissions.

Deterministic policy violations are checked separately from both statistical scores — never conflate a rule violation with an anomaly score. Both scores are normalized for display, not calibrated probabilities. The evidence package handed to the investigation agents (§8) carries both scores plus which features drove each.

## 8. Investigation and Governance

- **Risk agent** — investigates malfunction/compromise/exposure from read-only evidence.
- **Business-context agent** — checks invoices, supplier history, and known business events for legitimate explanations; produces evidence-based agent messages, surfaced live in the UI.
- **Governor** — synthesizes both into a bounded decision after one rebuttal round.
- **Deterministic gateway** — the only thing that can actually change enforced state. Permission states: **Allow / Restrict / Escalate / Suspend**. The LLM proposes; the gateway validates against allowed fields/limits and applies versioned config patches. Hard policy limits always win regardless of AI recommendation.

## 9. Architecture

```mermaid
flowchart TD
 A[Accounts payable agent] --> G[Instrumented execution gateway]
 G -->|Permitted actions| B[Nexus Banking simulator]
 G --> E[Event stream and MongoDB]
 E --> M[Behavioral monitor: corporate + agent Isolation Forests]
 M -->|Anomaly| R[Risk agent]
 M -->|Anomaly| C[Business-context agent]
 K[Cognee incident memory] --> R
 K --> C
 R --> D[Governor agent]
 C --> D
 D --> V[Deterministic patch validator]
 V --> G
 G --> F[Recovery evaluation]
 F --> E
 E --> U[React command center and banking UI]
```

## 10. Demo Scenarios

| Scenario | Evidence | Expected governance outcome |
|---|---|---|
| A — Normal | Expected supplier, amount, validated invoice | Allow |
| B — Timeout/retry loop | Repeated calls, unresolved status | Pause retries, reconcile, resume |
| C — Unauthorized beneficiary | No matching invoice/approved supplier | Block, restrict/suspend, escalate |
| D — Legitimate seasonal spike (stretch) | Unusual amount, verified documentation | Allow within policy, or request approval — not suspension |
| E — Cumulative liquidity depletion (stretch) | Individually valid payments threaten reserve | Restrict nonessential spend |

Run A, B, C as the core demo scenarios; D and E are stretch once the core loop works. D is the one that proves the system doesn't just over-block on any deviation.

## 11. Stack

Backend: Python, FastAPI, Pydantic, scikit-learn, MongoDB, Cognee, SSE for live events.
Frontend: React, Vite, TypeScript, Tailwind, React Flow (agent journey graph), Framer Motion (animation), Recharts (anomaly trend) — one command center view plus an adjacent Nexus Banking tab reading the same backend state.

Sponsor integrations — confirm actual capabilities at kickoff, don't assume:

| Sponsor | Role | Priority |
|---|---|---|
| MongoDB | Telemetry, financial state, config, audit history | Core |
| Cognee | Prior incidents, policies, successful interventions | Core |
| Archil | Persistent execution artifacts / workspace, if offering fits | Conditional |
| Coder | Dev workspace | Optional |
| Nimble | External counterparty context | Stretch |
| Oasis | Privacy/confidential execution, if supported | Stretch |

## 12. Five-Hour Build Plan (2 developers)

| Time | Developer A | Developer B |
|---|---|---|
| 0:00–0:30 | Agree event/entity schema contracts (§5), confirm sponsor access | Same — joint session |
| 0:30–1:30 | Gateway + payments agent + Nexus Banking simulator endpoints | Synthetic generator (§6) + seed data into MongoDB |
| 1:30–2:30 | Risk, business-context, and governor agents; patch validation | Train both Isolation Forests (§7); wire live scoring into event stream |
| 2:30–3:30 | Cognee integration; end-to-end gateway enforcement tests | React command center scaffold + banking tab |
| 3:30–4:15 | Joint: animation/integration polish, connect UI to live SSE events | Joint |
| 4:15–5:00 | Joint: run scenarios A–C end to end, fix gaps, rehearse pitch, record backup demo | Joint |

First milestone: one real end-to-end retry-loop scenario (B) working. Then add normal (A) and unauthorized-beneficiary (C). Cut secondary pages and optional integrations before cutting enforcement tests.

## 13. Future Roadmap

Deferred from this MVP — valuable next steps once the core loop (baseline → anomaly → investigation → governance → recovery) is proven live:

- **Explainability and behavioral drift analysis.** Go beyond a point-in-time anomaly score: rank contributing features per alert, track short-window vs. long-window rolling averages to catch *gradual drift* (e.g., retry rate creeping up over many tasks) rather than only sudden spikes, and generate a structured, stored explanation artifact per alert (point deviation + trend + cited evidence + narrative) surfaced in a dedicated "Behavioral Drift" UI panel. This is the strongest differentiator from generic fraud-detection tooling and is worth building once the core governance loop is demo-stable.
- **Corporate context knowledge graph.** Model the corporation's business rhythm as queryable entities — verified business events/calendar (seasonal peaks, new contracts, M&A), supplier relationship metadata (tenure, contract terms, transaction history), and policy change history — so the business-context agent can cite a verified fact instead of inferring one. Natural fit for Cognee as a knowledge graph, not just incident memory.
- **Multi-agent scope.** Extend to 2+ agents with distinct delegated permissions (the original ask in doc B), exercising permission differentiation across agents — the per-agent baseline and config-versioning design already generalizes to this.
- **Additional sponsor integrations** (Archil, Nimble, Oasis) once the core loop is proven and time allows.

## 14. Checklist

- [ ] Confirm sponsor access, runtime LLM, and judging rules.
- [ ] Fix event/entity schema contract (§5) before any other code.
- [ ] Build synthetic generator + seed Nexus Banking; confirm reproducible reset.
- [ ] (Optional) pull 1 AML dataset + 1 agent-trace dataset for calibration only — drop fast if friction.
- [ ] Train both Isolation Forests (corporate + agent) on normal-only data; confirm no label leakage.
- [ ] Build gateway + payments agent; confirm all writes route through the gateway.
- [ ] Build risk/business-context/governor agents with bounded, versioned config patches.
- [ ] Connect MongoDB + Cognee.
- [ ] Build React command center + banking tab off live SSE events only (no fabricated outcomes).
- [ ] Run scenarios A, B, C end to end; D and E if time allows.
- [ ] Measure outcomes, rehearse pitch, record backup demo.

## Assumptions and Limitations

Consolidated design document, not an implemented system. Sponsor capabilities and the calibration datasets in §4.2 have not been independently reverified here — check them in the first 15 minutes and drop any that don't pan out rather than debugging mid-build. All scenario thresholds are illustrative. Production deployment would require security, model-risk, legal, and operational review.
