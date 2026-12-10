"""Combine Locust CSV output into tidy tables and summary statistics."""
import argparse
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
AGG = "ALL (aggregated)"
RUN_RE = re.compile(r"u(\d+)_r(\d+)_")

LOCUST_COLUMNS = {
    "Request Count": "requests",
    "Failure Count": "failures",
    "Average Response Time": "avg_ms",
    "Median Response Time": "median_ms",
    "95%": "p95_ms",
    "Requests/s": "rps",
}


def parse_run_name(path):
    match = RUN_RE.search(path.name)
    return (int(match.group(1)), int(match.group(2))) if match else None


def run_duration(raw_dir, default=60):
    """Run length in seconds, read from experiment_metadata.json when available."""
    meta = raw_dir / "experiment_metadata.json"
    if meta.exists():
        try:
            return float(json.loads(meta.read_text())["environment"]["settings"]["duration"])
        except (KeyError, ValueError):
            pass
    return float(default)


def load_runs(raw_dir):
    duration = run_duration(raw_dir)
    frames = []
    for path in sorted(raw_dir.glob("*_stats.csv")):
        parsed = parse_run_name(path)
        if parsed is None or path.name.endswith("_stats_history.csv"):
            continue
        df = pd.read_csv(path)
        missing = [c for c in LOCUST_COLUMNS if c not in df.columns]
        if missing:
            raise SystemExit(f"{path.name}: missing columns {missing}.\nFound: {list(df.columns)}")
        df = df[["Type", "Name", *LOCUST_COLUMNS]].rename(columns=LOCUST_COLUMNS)
        df["endpoint"] = [
            AGG if name == "Aggregated" else f"{typ} {name}"
            for typ, name in zip(df["Type"], df["Name"])
        ]
        df["users"], df["rep"] = parsed
        frames.append(df.drop(columns=["Type", "Name"]))
    if not frames:
        raise SystemExit(f"No *_stats.csv files found in {raw_dir}")

    runs = pd.concat(frames, ignore_index=True)
    # Locust's own "Requests/s" divides by the time since the FIRST completed request,
    # which overstates throughput when a run stalls at the start. We therefore use
    # completed requests / configured run length (identical to Locust's value when
    # no stall occurs) and keep Locust's figure for reference.
    runs["rps_locust"] = runs["rps"]
    runs["rps"] = runs["requests"] / duration
    runs["successes"] = runs["requests"] - runs["failures"]
    runs["error_pct"] = (runs["failures"] / runs["requests"] * 100).where(runs["requests"] > 0, 0.0)
    return runs


def summarise(runs):
    rows = []
    for (endpoint, users), g in runs.groupby(["endpoint", "users"]):
        total = g["requests"].sum()
        failed = g["failures"].sum()
        rows.append(
            {
                "endpoint": endpoint,
                "users": users,
                "runs": len(g),
                "total_requests": total,
                "successful": g["successes"].sum(),
                "failed": failed,
                "error_pct": failed / total * 100 if total else 0.0,
                "avg_ms": (g["avg_ms"] * g["requests"]).sum() / total if total else float("nan"),
                "avg_ms_std": g["avg_ms"].std(),
                "median_ms": g["median_ms"].mean(),
                "p95_ms": g["p95_ms"].mean(),
                "p95_ms_std": g["p95_ms"].std(),
                "rps": g["rps"].mean(),
                "rps_std": g["rps"].std(),
            }
        )
    summary = pd.DataFrame(rows).sort_values(["endpoint", "users"]).reset_index(drop=True)
    return summary.fillna({"avg_ms_std": 0.0, "p95_ms_std": 0.0, "rps_std": 0.0})


def degradation(summary):
    rows = []
    for endpoint, g in summary.groupby("endpoint"):
        g = g.sort_values("users")
        base = g.iloc[0]
        for _, r in g.iterrows():
            rows.append(
                {
                    "endpoint": endpoint,
                    "users": r["users"],
                    "baseline_users": base["users"],
                    "avg_vs_baseline": r["avg_ms"] / base["avg_ms"] if base["avg_ms"] else float("nan"),
                    "p95_vs_baseline": r["p95_ms"] / base["p95_ms"] if base["p95_ms"] else float("nan"),
                }
            )
    return pd.DataFrame(rows)


def failure_breakdown(raw_dir):
    frames = []
    for path in sorted(raw_dir.glob("*_failures.csv")):
        parsed = parse_run_name(path)
        if parsed is None:
            continue
        try:
            df = pd.read_csv(path)
        except pd.errors.EmptyDataError:
            continue
        if df.empty:
            continue
        df["users"] = parsed[0]
        frames.append(df)
    columns = ["users", "Method", "Name", "Error", "Occurrences"]
    if not frames:
        return pd.DataFrame(columns=columns)
    return (
        pd.concat(frames, ignore_index=True)
        .groupby(["users", "Method", "Name", "Error"], as_index=False)["Occurrences"]
        .sum()
    )


def main():
    parser = argparse.ArgumentParser(description="Analyse Locust results.")
    parser.add_argument("--raw-dir", default="results/raw")
    parser.add_argument("--processed-dir", default="results/processed")
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir).resolve()
    out_dir = Path(args.processed_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    runs = load_runs(raw_dir)
    summary = summarise(runs)
    runs.to_csv(out_dir / "all_runs.csv", index=False)
    summary.to_csv(out_dir / "summary.csv", index=False)
    degradation(summary).to_csv(out_dir / "degradation.csv", index=False)
    failure_breakdown(raw_dir).to_csv(out_dir / "failure_breakdown.csv", index=False)

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    show = ["users", "runs", "total_requests", "successful", "failed",
            "error_pct", "avg_ms", "median_ms", "p95_ms", "rps"]
    print("\n=== Overall (all endpoints combined) ===")
    print(summary[summary["endpoint"] == AGG][show].round(2).to_string(index=False))
    print("\n=== Per endpoint ===")
    print(summary[summary["endpoint"] != AGG][["endpoint", *show]].round(2).to_string(index=False))
    print(f"\nSaved CSVs to {out_dir}")


if __name__ == "__main__":
    main()