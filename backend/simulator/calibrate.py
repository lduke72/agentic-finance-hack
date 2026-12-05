"""Derive distribution parameters from the two calibration datasets (plan §4.2).

Only summary statistics are kept (written to calibration.json); no raw rows are
stored or replayed in the demo. Run once with network access:

    python backend/simulator/calibrate.py

The generator reads calibration.json and runs fully offline afterwards.
"""
from __future__ import annotations

import json
import random
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

API = "https://datasets-server.huggingface.co/rows"
AML_DATASET = "eexzzm/IBM-Transactions-for-Anti-Money-Laundering-HI-Small-Trans"
AML_TOTAL_ROWS = 5_078_345
AGENT_DATASET = "pyromind/agentic-tool-call-dataset-12k"
OUT = Path(__file__).with_name("calibration.json")

# Payment formats that resemble corporate accounts-payable rails.
AP_FORMATS = {"ACH", "Wire", "Cheque"}
CHARS_PER_TOKEN = 4.0  # standard rough heuristic for English/JSON text


def fetch_rows(dataset: str, config: str, offset: int, length: int, retries: int = 3) -> list[dict]:
    qs = urllib.parse.urlencode(
        {"dataset": dataset, "config": config, "split": "train", "offset": offset, "length": length}
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(f"{API}?{qs}", timeout=60) as resp:
                return [r["row"] for r in json.load(resp)["rows"]]
        except Exception as exc:  # network hiccups / rate limits
            if attempt == retries - 1:
                print(f"  skip offset {offset}: {exc}")
                return []
            time.sleep(2 * (attempt + 1))
    return []


def pct(values, qs=(5, 25, 50, 75, 95, 99)) -> dict:
    arr = np.asarray(values, dtype=float)
    return {f"p{q}": round(float(np.percentile(arr, q)), 2) for q in qs}


# --------------------------------------------------------------------------- AML
def calibrate_transactions(n_pages: int = 40) -> dict:
    print(f"Sampling {n_pages} pages of IBM AML HI-Small ...")
    rng = random.Random(7)
    rows: list[dict] = []
    for _ in range(n_pages):
        rows += fetch_rows(AML_DATASET, "default", rng.randrange(0, AML_TOTAL_ROWS - 100), 100)
    clean = [r for r in rows if r["Is Laundering"] == 0 and r["Payment Currency"] == "US Dollar"]
    ap = [r for r in clean if r["Payment Format"] in AP_FORMATS and r["Amount Paid"] >= 1]

    by_format = {}
    for fmt in sorted(AP_FORMATS):
        amts = [r["Amount Paid"] for r in ap if r["Payment Format"] == fmt]
        if len(amts) < 10:
            continue
        logs = np.log(amts)
        by_format[fmt] = {
            "n": len(amts),
            "log_mean": round(float(logs.mean()), 4),
            "log_std": round(float(logs.std()), 4),
            **pct(amts),
        }

    fmt_counts = {f: sum(r["Payment Format"] == f for r in ap) for f in AP_FORMATS}
    total = sum(fmt_counts.values()) or 1
    hours = [int(r["Timestamp"].split(" ")[1].split(":")[0]) for r in clean]
    hour_hist = np.bincount(hours, minlength=24) / max(len(hours), 1)

    return {
        "source": AML_DATASET,
        "rows_sampled": len(rows),
        "rows_used_ap_usd_clean": len(ap),
        "format_mix": {f: round(c / total, 4) for f, c in fmt_counts.items()},
        "amount_by_format": by_format,
        "hour_of_day_dist": [round(float(x), 4) for x in hour_hist],
    }


# ------------------------------------------------------------------ agent traces
def _tokens(text) -> int:
    if not isinstance(text, str):
        text = json.dumps(text)
    return int(len(text) / CHARS_PER_TOKEN)


def calibrate_agent(n_short_pages: int = 10, n_long_pages: int = 1) -> dict:
    print(f"Sampling {n_short_pages} short + {n_long_pages} long pages of agent traces ...")
    rng = random.Random(11)
    convs: list[list[dict]] = []
    for _ in range(n_short_pages):
        convs += [r["messages"] for r in fetch_rows(AGENT_DATASET, "short", rng.randrange(0, 9900), 100)]
    for _ in range(n_long_pages):
        convs += [r["messages"] for r in fetch_rows(AGENT_DATASET, "long", rng.randrange(0, 1900), 100)]

    tool_calls_per_conv, turns_per_conv, calls_per_turn = [], [], []
    sys_tok, user_tok, asst_tok, result_tok = [], [], [], []
    repeated_call_ratio, n_results, n_errors = [], 0, 0

    for msgs in convs:
        if isinstance(msgs, str):
            msgs = json.loads(msgs)
        calls, turns, sigs = 0, 0, []
        for m in msgs:
            role = m.get("role")
            if role == "system":
                sys_tok.append(_tokens(m.get("content", "")))
            elif role == "user":
                user_tok.append(_tokens(m.get("content", "")))
            elif role == "assistant":
                asst_tok.append(_tokens(m.get("content", "") or ""))
                tcs = m.get("tool_calls") or []
                if tcs:
                    turns += 1
                    calls += len(tcs)
                    calls_per_turn.append(len(tcs))
                    for tc in tcs:
                        fn = tc.get("function", {})
                        sigs.append((fn.get("name"), json.dumps(fn.get("arguments"), sort_keys=True)))
            elif role == "tool":
                n_results += 1
                content = str(m.get("content", ""))
                result_tok.append(_tokens(content))
                if '"error"' in content.lower() or content.lower().startswith("error"):
                    n_errors += 1
        if calls:
            tool_calls_per_conv.append(calls)
            turns_per_conv.append(turns)
            repeated_call_ratio.append(1 - len(set(sigs)) / len(sigs))

    return {
        "source": AGENT_DATASET,
        "conversations_sampled": len(convs),
        "tool_calls_per_task": {"mean": round(float(np.mean(tool_calls_per_conv)), 3), **pct(tool_calls_per_conv)},
        "llm_turns_per_task": {"mean": round(float(np.mean(turns_per_conv)), 3), **pct(turns_per_conv)},
        "parallel_calls_per_turn": {"mean": round(float(np.mean(calls_per_turn)), 3), **pct(calls_per_turn)},
        "system_prompt_tokens": pct(sys_tok),
        "user_message_tokens": pct(user_tok),
        "assistant_output_tokens": pct(asst_tok),
        "tool_result_tokens": pct(result_tok),
        "tool_error_rate": round(n_errors / max(n_results, 1), 4),
        "repeated_call_ratio_mean": round(float(np.mean(repeated_call_ratio)), 4),
    }


def main() -> None:
    out = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "note": "Summary statistics only; used to parameterize generate.py. No raw rows retained.",
        "transactions": calibrate_transactions(),
        "agent": calibrate_agent(),
    }
    OUT.write_text(json.dumps(out, indent=2))
    print(f"Wrote {OUT}")
    print(json.dumps(out, indent=2)[:4000])


if __name__ == "__main__":
    main()
