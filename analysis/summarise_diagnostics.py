"""Summarise diagnostic experiments: Locust results + pool / thread / CPU monitors.

Usage:
    python analysis/summarise_diagnostics.py --dir results/diag_C

Reads <dir>/<config>/u<users>_r<rep>_* files written by load_tests/run_diagnostics.py
and writes <dir>/diag_runs.csv (one row per run) and <dir>/diag_summary.csv
(mean over repetitions, one row per configuration x users).
"""
import argparse
import json
import re
from pathlib import Path

import pandas as pd

RUN_RE = re.compile(r"u(\d+)_r(\d+)_stats\.csv$")


def stall_and_first_failure(history_path):
    """Longest period (s) with no completed request, and time of the first failure."""
    h = pd.read_csv(history_path)
    h = h[(h["Name"] == "Aggregated") & (h["User Count"] > 0)].sort_values("Timestamp")
    if h.empty:
        return float("nan"), float("nan")
    t0 = h["Timestamp"].iloc[0]
    last_change_t, prev_count, longest, first_fail = t0, None, 0, float("nan")
    for _, row in h.iterrows():
        t, count = row["Timestamp"], row["Total Request Count"]
        if prev_count is None or count != prev_count:
            last_change_t = t
        longest = max(longest, t - last_change_t)
        if pd.isna(first_fail) and row["Total Failure Count"] > 0:
            first_fail = t - t0
        prev_count = count
    return float(longest), first_fail


def monitor_stats(path, key_limit):
    if not path.exists():
        return {}
    m = pd.read_csv(path)
    if m.empty:
        return {}
    return {
        "pool_max_checked_out": m["pool_checked_out"].max(),
        "pool_pct_time_full": (m["pool_checked_out"] >= m[key_limit]).mean() * 100,
        "threads_max_busy": m["threads_busy"].max(),
        "threads_pct_time_full": (m["threads_busy"] >= m["threads_total"]).mean() * 100,
    }


def resource_stats(path):
    if not path.exists():
        return {}
    r = pd.read_csv(path)
    if r.empty:
        return {}
    return {
        "server_cpu_mean": r["server_cpu_pct"].mean(),
        "server_cpu_max": r["server_cpu_pct"].max(),
        "locust_cpu_mean": r["locust_cpu_pct"].mean(),
        "system_cpu_mean": r["system_cpu_pct"].mean(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", required=True)
    args = parser.parse_args()
    root = Path(args.dir).resolve()
    meta = json.loads((root / "experiment_metadata.json").read_text())
    duration = float(meta["environment"]["settings"]["duration"])

    rows = []
    for stats_path in sorted(root.glob("*/*_stats.csv")):
        match = RUN_RE.search(stats_path.name)
        if not match:
            continue
        config = stats_path.parent.name
        users, rep = int(match.group(1)), int(match.group(2))
        tag = f"u{users}_r{rep}"
        folder = stats_path.parent

        agg = pd.read_csv(stats_path)
        agg = agg[agg["Name"] == "Aggregated"].iloc[0]
        requests, failures = int(agg["Request Count"]), int(agg["Failure Count"])
        stall, first_fail = stall_and_first_failure(folder / f"{tag}_stats_history.csv")

        log_file = folder / "logs" / f"server_{tag}.log"
        pool_errors = log_file.read_text(errors="ignore").count("QueuePool limit") if log_file.exists() else float("nan")

        row = {
            "config": config, "users": users, "rep": rep,
            "requests": requests, "failures": failures,
            "error_pct": failures / requests * 100 if requests else 0.0,
            "avg_ms": agg["Average Response Time"], "median_ms": agg["Median Response Time"],
            "p95_ms": agg["95%"],
            "rps": requests / duration,                 # completed requests / run length
            "rps_locust": agg["Requests/s"],            # Locust's own figure (overstated after a stall)
            "longest_stall_s": stall, "first_failure_s": first_fail,
            "server_pool_errors": pool_errors,
        }
        row.update(monitor_stats(folder / f"monitor_{tag}.csv", "pool_limit"))
        row.update(resource_stats(folder / f"resources_{tag}.csv"))
        rows.append(row)

    if not rows:
        raise SystemExit(f"No runs found under {root}")
    runs = pd.DataFrame(rows).sort_values(["config", "users", "rep"])
    runs.to_csv(root / "diag_runs.csv", index=False)

    group = runs.groupby(["config", "users"], as_index=False)
    summary = group.agg(
        reps=("rep", "count"), requests=("requests", "sum"), failures=("failures", "sum"),
        avg_ms=("avg_ms", "mean"), p95_ms=("p95_ms", "mean"), rps=("rps", "mean"),
        rps_std=("rps", "std"), longest_stall_s=("longest_stall_s", "mean"),
        server_pool_errors=("server_pool_errors", "sum"),
        pool_max_checked_out=("pool_max_checked_out", "max"),
        pool_pct_time_full=("pool_pct_time_full", "mean"),
        threads_pct_time_full=("threads_pct_time_full", "mean"),
        server_cpu_mean=("server_cpu_mean", "mean"), locust_cpu_mean=("locust_cpu_mean", "mean"),
        system_cpu_mean=("system_cpu_mean", "mean"),
    )
    summary["error_pct"] = summary["failures"] / summary["requests"] * 100
    summary.to_csv(root / "diag_summary.csv", index=False)

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(summary.round(2).to_string(index=False))
    print(f"\nSaved: {root / 'diag_runs.csv'} and {root / 'diag_summary.csv'}")


if __name__ == "__main__":
    main()
