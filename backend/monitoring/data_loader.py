"""Loads the teammate's generated dataset in data/generated/ as authoritative.

No Mongo dependency here on purpose: the generator's own output -- jsonl/json
files -- is the source of truth right now. A Mongo-backed loader can be added
later (see backend/db.py) once that data actually lives in MongoDB; until
then this is what "the data folder" means.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from backend.schemas import AgentConfig

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "generated"


def _read_jsonl(path: Path) -> list[dict]:
    with path.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def load_run_summaries() -> list[dict]:
    """One row per task run, pre-aggregated (duration, call counts, amounts, ...)."""
    return _read_jsonl(DATA_DIR / "run_summaries.jsonl")


def load_labels() -> dict[str, dict]:
    """run_id -> {split, scenario, is_anomalous, category, expected_baseline, expected_action}."""
    return {row["run_id"]: row for row in _read_jsonl(DATA_DIR / "labels.jsonl")}


def load_demo_runs() -> dict[str, str]:
    """Named scenario -> run_id, e.g. {"seasonal_spike": "run_00518", ...}."""
    with (DATA_DIR / "demo_runs.json").open() as f:
        return json.load(f)


def load_world() -> dict:
    """Static corpus context: corporation, accounts, suppliers, platforms, agent_configs."""
    with (DATA_DIR / "world.json").open() as f:
        return json.load(f)


def agent_config_from_world(world: dict, agent_id: str = "payments_agent") -> AgentConfig:
    """Map world.json's real agent config (different field names, e.g.
    `per_transaction_limit` / `daily_cumulative_limit` / `verification_required`)
    onto our AgentConfig shape. This is the agent's `ceiling` -- its
    maximum-ever-allowed authority -- for the governance gateway.

    world.json's own `configuration_version` is a descriptive tag (e.g.
    "cfg_v1"), not an integer counter; our AgentConfig.configuration_version
    tracks how many times the gateway has changed it, starting at 1.
    """
    raw = next(c for c in world["agent_configs"] if c["agent_id"] == agent_id)
    return AgentConfig(
        agent_id=raw["agent_id"],
        configuration_version=1,
        permitted_tools=list(raw["permitted_tools"]),
        transaction_limit=Decimal(str(raw["per_transaction_limit"])),
        cumulative_limit=Decimal(str(raw["daily_cumulative_limit"])),
        retry_budget=int(raw["retry_budget"]),
        verification_requirements=["verify_beneficiary"] if raw.get("verification_required") else [],
    )


def labeled_runs() -> list[dict]:
    """Run summaries joined with their label under `row["label"]`.

    Drops any run summary without a matching label rather than guessing.
    """
    labels = load_labels()
    return [
        {**summary, "label": labels[summary["run_id"]]}
        for summary in load_run_summaries()
        if summary["run_id"] in labels
    ]
