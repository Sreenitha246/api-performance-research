"""Create graphs from results/processed/summary.csv."""
import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write image files; no display needed
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
AGG = "ALL (aggregated)"


def finish(fig, ax, title, xlabel, ylabel, users, path):
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if users is not None:
        ax.set_xticks(users)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print("saved", path)


def aggregate_line(summary, y, err, ylabel, title, path):
    d = summary[summary["endpoint"] == AGG].sort_values("users")
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.errorbar(d["users"], d[y], yerr=d[err] if err else None, marker="o", capsize=4)
    finish(fig, ax, title, "Concurrent users", ylabel, d["users"], path)


def endpoint_bars(summary, path):
    d = summary[summary["endpoint"] != AGG]
    pivot = d.pivot(index="endpoint", columns="users", values="avg_ms")
    ax = pivot.plot(kind="bar", figsize=(11, 6))
    ax.legend(title="Concurrent users")
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    finish(ax.figure, ax, "Average response time by endpoint", "Endpoint",
           "Average response time (ms)", None, path)


def endpoint_lines(summary, path):
    d = summary[summary["endpoint"] != AGG]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for endpoint, g in d.groupby("endpoint"):
        g = g.sort_values("users")
        ax.errorbar(g["users"], g["p95_ms"], yerr=g["p95_ms_std"], marker="o",
                    capsize=3, label=endpoint)
    ax.legend(fontsize=8)
    finish(fig, ax, "p95 response time by endpoint", "Concurrent users",
           "p95 response time (ms)", sorted(d["users"].unique()), path)


def main():
    parser = argparse.ArgumentParser(description="Plot experiment results.")
    parser.add_argument("--processed-dir", default="results/processed")
    parser.add_argument("--graph-dir", default="results/graphs")
    args = parser.parse_args()

    summary_path = Path(args.processed_dir).resolve() / "summary.csv"
    if not summary_path.exists():
        raise SystemExit("summary.csv not found. Run analysis/analyse_results.py first.")
    out = Path(args.graph_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    summary = pd.read_csv(summary_path)

    aggregate_line(summary, "avg_ms", "avg_ms_std", "Average response time (ms)",
                   "Concurrent users vs average response time", out / "01_users_vs_avg_latency.png")
    aggregate_line(summary, "p95_ms", "p95_ms_std", "p95 response time (ms)",
                   "Concurrent users vs p95 latency", out / "02_users_vs_p95_latency.png")
    aggregate_line(summary, "rps", "rps_std", "Throughput (requests/second)",
                   "Concurrent users vs throughput", out / "03_users_vs_throughput.png")
    aggregate_line(summary, "error_pct", None, "Error rate (%)",
                   "Concurrent users vs error rate", out / "04_users_vs_error_rate.png")
    endpoint_bars(summary, out / "05_endpoint_avg_latency_comparison.png")
    endpoint_lines(summary, out / "06_endpoint_p95_vs_users.png")


if __name__ == "__main__":
    main()
