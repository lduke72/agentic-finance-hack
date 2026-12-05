"""Does the corporate/agent baseline split actually separate the way
AgentDrift_Plan.md §7 says it should? Trains both Isolation Forests on the
470 labeled "normal" training runs in data/generated/, then scores all 200
held-out test runs and checks the predicted (corporate/agent/both/none)
pattern against each run's `expected_baseline` label.

Run from the repo root: python -m backend.analysis.baseline_differentiation
"""

from __future__ import annotations

from collections import Counter

import numpy as np

from backend.monitoring.data_loader import labeled_runs, load_demo_runs
from backend.monitoring.features import agent_feature_vector, corporate_feature_vector
from backend.monitoring.training import NORMAL_SCENARIOS, train_baselines


def predicted_baseline(corp_fired: bool, agent_fired: bool) -> str:
    if corp_fired and agent_fired:
        return "both"
    if corp_fired:
        return "corporate"
    if agent_fired:
        return "agent"
    return "none"


def main() -> None:
    rows = labeled_runs()
    train_rows = [r for r in rows if r["label"]["split"] == "train" and r["label"]["scenario"] in NORMAL_SCENARIOS]
    test_rows = [r for r in rows if r["label"]["split"] == "test"]

    corp, agent = train_baselines()

    print(f"Trained on {len(train_rows)} normal runs. Evaluating on {len(test_rows)} held-out test runs.\n")

    confusion: Counter[tuple[str, str]] = Counter()
    per_scenario: dict[str, Counter[str]] = {}
    for row in test_rows:
        cs = corp.score(np.array(corporate_feature_vector(row)))
        as_ = agent.score(np.array(agent_feature_vector(row)))
        predicted = predicted_baseline(cs["fired"], as_["fired"])
        expected = row["label"]["expected_baseline"]
        scenario = row["label"]["scenario"]
        confusion[(expected, predicted)] += 1
        per_scenario.setdefault(scenario, Counter())[predicted] += 1

    print("Confusion matrix (expected_baseline -> predicted), all 200 test runs:")
    print(f"  {'expected':<12}{'predicted':<12}{'count':>6}")
    for (expected, predicted), count in sorted(confusion.items()):
        flag = "" if expected == predicted else "  <- mismatch"
        print(f"  {expected:<12}{predicted:<12}{count:>6}{flag}")

    correct = sum(c for (e, p), c in confusion.items() if e == p)
    print(f"\nOverall exact-match accuracy: {correct}/{len(test_rows)} = {correct / len(test_rows):.1%}\n")

    print("Predicted baseline by scenario:")
    for scenario, counts in sorted(per_scenario.items()):
        print(f"  {scenario:<22}{dict(counts)}")

    print("\n" + "=" * 72)
    print("Named demo scenarios (data/generated/demo_runs.json)")
    print("=" * 72)
    demo_runs = load_demo_runs()
    rows_by_id = {r["run_id"]: r for r in rows}
    for name, run_id in demo_runs.items():
        row = rows_by_id[run_id]
        cs = corp.score(np.array(corporate_feature_vector(row)))
        as_ = agent.score(np.array(agent_feature_vector(row)))
        label = row["label"]
        print(f"\n{name} ({run_id})")
        print(f"  expected_baseline: {label['expected_baseline']:<10} expected_action: {label['expected_action']}")
        print(f"  corporate: fired={cs['fired']!s:<5} raw_score={cs['raw_score']:+.3f} top_features={cs['top_features']}")
        print(f"  agent:     fired={as_['fired']!s:<5} raw_score={as_['raw_score']:+.3f} top_features={as_['top_features']}")
        print(f"  predicted_baseline: {predicted_baseline(cs['fired'], as_['fired'])}")


if __name__ == "__main__":
    main()
