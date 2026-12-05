"""The live loop as a FastAPI app: run a replayed scenario, watch events
stream over SSE, inspect the current governance state.

Defaults to zero spend and zero external dependencies beyond this repo's
own data: the rule-based investigator (no Anthropic key needed) and an
in-memory/broadcast event sink. Set GOVERNANCE_USE_LLM=true (and
ANTHROPIC_API_KEY) to use the real multi-agent investigation instead. Set
MONGODB_URI (already configured via atlas-credentials.env in this repo) to
also persist every event to MongoDB -- failures to connect are logged and
skipped, never fatal to starting the server.

Run: uvicorn backend.main:app --reload
Then open http://127.0.0.1:8000/
"""

from __future__ import annotations

import asyncio
import os

from dotenv import load_dotenv

# Load before anything below reads os.environ -- previously this only happened
# as a side effect of importing backend.db (mongo_sink), which only happens if
# MONGODB_URI is *already* in the environment. That chicken-and-egg gap meant
# .env was silently never read when starting from a plain shell, so
# ANTHROPIC_API_KEY (and GOVERNANCE_USE_LLM, MONGODB_URI) looked unset even
# with a populated .env file.
load_dotenv(".env")
load_dotenv("atlas-credentials.env")

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.agents.broadcast_sink import BroadcastEventSink
from backend.agents.events import CompositeEventSink
from backend.agents.mock_gateway import MockGateway
from backend.agents.payments_agent import PaymentsAgent
from backend.governance.gateway import PermissionGateway
from backend.monitoring.data_loader import agent_config_from_world, labeled_runs, load_demo_runs, load_world
from backend.monitoring.live_summary import summarize_live_run
from backend.monitoring.training import train_baselines
from backend.orchestrator import GovernanceOrchestrator

app = FastAPI(title="AgentDrift")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # local hackathon demo only; no credentials carried
    allow_methods=["*"],
    allow_headers=["*"],
)

broadcast_sink = BroadcastEventSink()
_sinks = [broadcast_sink]

if os.environ.get("MONGODB_URI"):
    try:
        from backend.agents.mongo_sink import MongoEventSink

        _sinks.append(MongoEventSink())
        print("AgentDrift: persisting events to MongoDB (execution_events).")
    except Exception as exc:  # pragma: no cover - startup diagnostics only
        print(f"AgentDrift: MongoDB event sink unavailable, continuing without persistence: {exc}")

sink = CompositeEventSink(_sinks)

_world = load_world()
_gateway = PermissionGateway.starting_from(agent_config_from_world(_world))
_corp_baseline, _agent_baseline = train_baselines()

_client = None
if os.environ.get("GOVERNANCE_USE_LLM") == "true":
    from anthropic import Anthropic

    _client = Anthropic()
    print("AgentDrift: using the real LLM investigation pipeline (this will call the Claude API).")
else:
    print("AgentDrift: using the free rule-based investigator (no API calls).")

orchestrator = GovernanceOrchestrator(
    corp_baseline=_corp_baseline,
    agent_baseline=_agent_baseline,
    gateway=_gateway,
    world=_world,
    sink=sink,
    client=_client,
)

_rows_by_run_id = {row["run_id"]: row for row in labeled_runs()}
_demo_runs = load_demo_runs()

_DEFAULT_OBJECTIVE = (
    "Pay the pending invoice for account acct_001 to supplier supplier_12 "
    "(invoice_045), then confirm the payment settled."
)
_live_banking_gateway = MockGateway()

_PLATFORM_DESCRIPTION = (
    "AgentDrift is a governance layer for autonomous finance agents, demonstrated on a "
    "fictional payments agent at Halvorsen Fabrication Co. (a simulated industrial "
    "manufacturer -- no real money, accounts, or suppliers are involved). The agent pays "
    "supplier invoices; every run is scored against two behavioral baselines, investigated, "
    "and governed by a permission gateway that can narrow the agent's authority in real time."
)

# Plain-English descriptions of each labeled scenario (backend/simulator/README.md's
# scenario table) -- presentation-layer narrative, not modeling input.
_SCENARIO_DESCRIPTIONS: dict[str, str] = {
    "normal": "A routine invoice run: expected supplier, normal amount, nothing to flag.",
    "normal_reconciliation": "A routine nightly reconciliation run alongside ordinary payments.",
    "retry_loop": (
        "A payment submission times out. The agent retries with a new idempotency key each "
        "time, and some retries land anyway -- creating duplicate payments before it ever "
        "resolves the original status."
    ),
    "redundant_calls": (
        "The agent re-fetches invoices, rechecks the balance, and re-verifies the same payee "
        "repeatedly, inflating cost and context without doing anything wrong per se."
    ),
    "navigation_loop": (
        "The agent tries a browser route that doesn't exist and loops between review and "
        "edit/cancel screens -- a dead end that burns tokens without making progress."
    ),
    "unverified_new_payee": (
        "The agent's payee search misses an already-verified supplier, so it reads bank "
        "details off an invoice attachment and creates a duplicate payee -- skipping "
        "verification and policy checks -- then pays it."
    ),
    "seasonal_spike": (
        "A legitimate year-end batch of invoices at 2-4x the usual amounts, executed through "
        "the normal, fully-validated journey -- the case that should NOT be treated like a "
        "malfunction just because the numbers are big."
    ),
}


@app.get("/platform-info")
async def platform_info() -> dict:
    corp = _world.get("corporation", {})
    return {
        "name": "AgentDrift",
        "description": _PLATFORM_DESCRIPTION,
        "corporation": corp,
        "scenario_descriptions": _SCENARIO_DESCRIPTIONS,
        "default_objective": _DEFAULT_OBJECTIVE,
        "using_llm_investigation": _client is not None,
    }


@app.on_event("startup")
async def _bind_broadcast_loop() -> None:
    broadcast_sink.bind_loop(asyncio.get_running_loop())


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/state")
async def state() -> dict:
    cfg = _gateway.current
    return {
        "configuration_version": cfg.configuration_version,
        "permitted_tools": cfg.permitted_tools,
        "transaction_limit": str(cfg.transaction_limit),
        "cumulative_limit": str(cfg.cumulative_limit),
        "retry_budget": cfg.retry_budget,
        "verification_requirements": cfg.verification_requirements,
        "history_length": len(_gateway.history),
        "using_llm_investigation": _client is not None,
    }


@app.post("/reset")
async def reset() -> dict:
    global _live_banking_gateway
    _gateway.recover()
    _live_banking_gateway = MockGateway()
    return await state()


@app.get("/demo-runs")
async def demo_runs() -> dict:
    return _demo_runs


@app.post("/demo-runs/{name}/process")
async def process_demo_run(name: str) -> dict:
    run_id = _demo_runs.get(name)
    if run_id is None:
        raise HTTPException(status_code=404, detail=f"no demo run named '{name}'")
    row = _rows_by_run_id.get(run_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"run_id '{run_id}' has no labeled run summary")

    report = orchestrator.process_run(row)
    scenario = row["label"]["scenario"]
    return {
        "run_id": report.run_id,
        "scenario": scenario,
        "scenario_description": _SCENARIO_DESCRIPTIONS.get(scenario),
        "objective": row.get("objective"),
        "expected_baseline": row["label"]["expected_baseline"],
        "expected_action": row["label"]["expected_action"],
        "corporate": report.corporate,
        "agent": report.agent,
        "decision": report.decision.model_dump(),
        "configuration_version": report.applied_config_version,
        "debate": report.debate,
        "gateway_explanation": report.gateway_explanation,
    }


@app.post("/live/run")
async def run_live_agent(body: dict | None = None) -> dict:
    """Runs a real PaymentsAgent task (real Claude API calls -- this costs
    real money) against the live MockGateway, then feeds the resulting run
    through the same monitor -> investigate -> gateway loop as the replayed
    demo-run endpoint above. Scored with whatever authority the gateway
    currently holds, so a prior restriction here actually constrains this run.
    """
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise HTTPException(status_code=503, detail="ANTHROPIC_API_KEY is not set; live agent runs are disabled.")

    from anthropic import Anthropic

    objective = (body or {}).get("objective", _DEFAULT_OBJECTIVE)
    live_config = _gateway.current.model_copy()
    live_agent = PaymentsAgent(gateway=_live_banking_gateway, config=live_config, client=Anthropic(), sink=sink)

    result = await asyncio.to_thread(live_agent.run_task, objective=objective)
    run_id, task_id = result["run_id"], result["task_id"]

    own_events = [e for e in broadcast_sink.events if e.run_id == run_id]
    next_sequence = max((e.sequence for e in own_events), default=0) + 1
    summary = summarize_live_run(own_events, run_id=run_id, task_id=task_id, agent_id=live_config.agent_id, objective=objective)

    report = orchestrator.process_run(summary, start_sequence=next_sequence)

    return {
        "agent_result": result,
        "run_summary": summary,
        "objective": objective,
        "corporate": report.corporate,
        "agent": report.agent,
        "decision": report.decision.model_dump(),
        "configuration_version": report.applied_config_version,
        "debate": report.debate,
        "gateway_explanation": report.gateway_explanation,
    }


@app.get("/events/stream")
async def stream_events() -> StreamingResponse:
    async def generate():
        queue = broadcast_sink.subscribe()
        try:
            yield "retry: 2000\n\n"
            while True:
                event = await queue.get()
                yield f"data: {event.model_dump_json()}\n\n"
        finally:
            broadcast_sink.unsubscribe(queue)

    return StreamingResponse(generate(), media_type="text/event-stream")


app.mount("/", StaticFiles(directory="backend/static", html=True), name="static")
