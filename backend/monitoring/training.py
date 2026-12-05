"""Trains the two baselines on the dataset's own normal/train split.

Shared by the analysis script and the live orchestrator so there is exactly
one place that defines "trained on what, with which features" -- the
orchestrator must score live/replayed runs against the same model the
offline evaluation in baseline_differentiation.py already validated at 78%
exact-match accuracy, not a second, silently different one.
"""

from __future__ import annotations

import numpy as np

from backend.monitoring.baseline import Baseline
from backend.monitoring.data_loader import labeled_runs
from backend.monitoring.features import (
    AGENT_FEATURE_NAMES,
    CORPORATE_FEATURE_NAMES,
    agent_feature_vector,
    corporate_feature_vector,
)

NORMAL_SCENARIOS = {"normal", "normal_reconciliation"}


def train_baselines() -> tuple[Baseline, Baseline]:
    rows = labeled_runs()
    train_rows = [r for r in rows if r["label"]["split"] == "train" and r["label"]["scenario"] in NORMAL_SCENARIOS]

    corp = Baseline("corporate", CORPORATE_FEATURE_NAMES)
    agent = Baseline("agent", AGENT_FEATURE_NAMES)
    corp.fit(np.array([corporate_feature_vector(r) for r in train_rows]))
    agent.fit(np.array([agent_feature_vector(r) for r in train_rows]))
    return corp, agent
