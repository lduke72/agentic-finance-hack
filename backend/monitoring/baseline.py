"""The two independent Isolation Forests from AgentDrift_Plan.md §7.

Each `Baseline` is trained once on normal runs only. `fired` is decided by
an explicit false-positive budget calibrated against the *training*
population's own score distribution -- not sklearn's `contamination="auto"`.
That default was checked empirically (see baseline_differentiation.py's
module docstring / dev notes) and flags ~17-18% of the model's own normal
training data as anomalous, which is useless for a monitoring system meant
to leave normal activity alone. A named false-positive budget (default 3%:
`fired` on ~3% of normal training data) is a deliberate, stated operating
point instead of an opaque default -- tune `false_positive_budget` if the
demo needs it looser/tighter.

Labels are never used to fit either model or pick the budget per-scenario
(plan §6.5) -- the budget is chosen once, against the normal population
only, then evaluated against labels afterwards.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest

_MAX_DISPLAY_Z = 50.0  # cap purely so top_features stays human-readable; never affects `fired`


class Baseline:
    def __init__(self, name: str, feature_names: list[str], false_positive_budget: float = 0.03) -> None:
        self.name = name
        self.feature_names = feature_names
        self.false_positive_budget = false_positive_budget
        self.model = IsolationForest(n_estimators=200, random_state=42)
        self._threshold: float | None = None
        self._train_mean: np.ndarray | None = None
        self._train_std: np.ndarray | None = None

    def fit(self, X: np.ndarray) -> None:
        self.model.fit(X)
        train_scores = self.model.score_samples(X)  # lower = more anomalous
        self._threshold = float(np.quantile(train_scores, self.false_positive_budget))
        self._train_mean = X.mean(axis=0)
        std = X.std(axis=0)
        std[std == 0] = 1e-9
        self._train_std = std

    def score(self, x: np.ndarray) -> dict[str, Any]:
        """Score one run. `fired` = this run's score fell below the budget-calibrated
        threshold from training. `raw_score` is the underlying score_samples value
        (lower = more anomalous), kept for display only -- not a calibrated
        probability (plan §7). `top_features` ranks this run's own features by
        |z-score| against the training population, capped for display -- a cheap
        attribution hint, not the full explainability artifact deferred to the roadmap.
        """
        x2d = x.reshape(1, -1)
        raw_score = float(self.model.score_samples(x2d)[0])
        fired = raw_score < self._threshold
        z = np.minimum(np.abs((x - self._train_mean) / self._train_std), _MAX_DISPLAY_Z)
        top_features = sorted(zip(self.feature_names, z.tolist()), key=lambda t: -t[1])[:3]
        return {
            "baseline": self.name,
            "fired": fired,
            "raw_score": raw_score,
            "threshold": self._threshold,
            "top_features": [(name, round(val, 2)) for name, val in top_features],
        }
