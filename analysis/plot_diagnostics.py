"""Figures and a condition table for the diagnostic experiments.

Reads results/diag_*/diag_runs.csv (made by summarise_diagnostics.py) and the
monitor files written during the runs. Every plotted value comes from those files.

Usage:   python analysis/plot_diagnostics.py
Output:  results/diag_figures/*.png  and  results/diag_figures/condition_table.csv
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

STALL_S = 10      # a run counts as "stalled" if it had a gap of >= 10 s without completed requests
LABELS = {
    "baseline": "15 connections, 40 threads",
    "pool30": "30 connections, 40 threads",
    "pool60": "60 connections, 40 threads",
    "threads100": "15 connections, 100 threads",
    "threads200": "15 connections, 200 threads",
    "wal": "WAL, 15 connections, 40 threads",
}


def load_runs(results):
    frames = []
    for path in sorted(results.glob("diag_*/diag_runs.csv")):
        df = pd.read_csv(path)
        df["experiment"] = path.parent.name
        frames.append(df)
    if not frames:
        raise SystemExit("No diag_runs.csv found. Run analysis/summarise_diagnostics.py first.")
    runs = pd.concat(frames, ignore_index=True)
    runs["stalled"] = runs["longest_stall_s"] >= STALL_S
    return runs


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print("saved", path)


def strip(ax, x, y, color="tab:blue"):
    jitter = np.random.default_rng(0).uniform(-0.12, 0.12, len(x))
    ax.scatter(np.asarray(x, dtype=float) + jitter, y, color=color, alpha=0.75, s=28, zorder=3)


def fig_collapse_probability(runs, out):
    d = runs[runs.config == "baseline"].groupby("users").agg(n=("rep", "count"), k=("stalled", "sum")).reset_index()
    d = d[d.users >= 50]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    xs = np.arange(len(d))
    ax.bar(xs, d.k / d.n * 100, color="tab:red", alpha=0.8, zorder=3)
    for x, k, n in zip(xs, d.k, d.n):
        ax.text(x, k / n * 100 + 2, f"{k}/{n}", ha="center", fontsize=9)
    ax.set_xticks(xs, d.users.astype(str))
    ax.set_ylim(0, 112)
    ax.set_xlabel("Concurrent users")
    ax.set_ylabel(f"Runs with a stall of {STALL_S} s or more (%)")
    ax.set_title("Collapse frequency, default configuration (15 connections, 40 worker threads)")
    ax.grid(axis="y", alpha=0.3, zorder=0)
    save(fig, out / "D1_collapse_probability.png")


def fig_throughput_per_run(runs, out):
    d = runs[(runs.config == "baseline") & (runs.users >= 50)]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    levels = sorted(d.users.unique())
    pos = {u: i for i, u in enumerate(levels)}
    strip(ax, d.users.map(pos), d.rps)
    means = d.groupby("users").rps.mean()
    ax.plot([pos[u] for u in means.index], means.values, color="black", lw=1, marker="_", ms=14, label="mean of runs", zorder=4)
    ax.set_xticks(range(len(levels)), [str(u) for u in levels])
    ax.set_xlabel("Concurrent users")
    ax.set_ylabel("Throughput (completed requests / 60 s)")
    ax.set_title("Throughput of every run, default configuration")
    ax.legend()
    ax.grid(alpha=0.3, zorder=0)
    save(fig, out / "D2_throughput_per_run_baseline.png")


def fig_saturation(runs, out):
    d = runs[runs.config == "baseline"].groupby("users")[["pool_pct_time_full", "threads_pct_time_full"]].mean().reset_index()
    d = d[(d.users >= 50) & (d.users <= 100)]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.plot(d.users, d.pool_pct_time_full, marker="o", label="all 15 connections in use")
    ax.plot(d.users, d.threads_pct_time_full, marker="s", label="all 40 worker threads busy")
    ax.set_xlabel("Concurrent users")
    ax.set_ylabel("Share of the run (%)")
    ax.set_title("How long each resource was exhausted (mean of runs)")
    ax.set_xticks(d.users)
    ax.grid(alpha=0.3)
    ax.legend()
    save(fig, out / "D3_resource_saturation_vs_users.png")


def fig_conditions(runs, out):
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    for ax, users in zip(axes, (100, 200)):
        d = runs[runs.users == users]
        order = [c for c in LABELS if c in set(d.config)]
        for i, cfg in enumerate(order):
            g = d[d.config == cfg]
            strip(ax, [i] * len(g), g.rps)
        ax.set_xticks(range(len(order)), [LABELS[c].replace(", ", "\n") for c in order], fontsize=7)
        ax.set_title(f"{users} concurrent users")
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylabel("Throughput of each run (requests/s)")
    fig.suptitle("Effect of connection-pool size, worker-thread limit and WAL (one point per run)")
    save(fig, out / "D4_conditions_throughput.png")


def find_monitor(results, config, users, rep):
    experiment_map = {
        ("baseline", 100): "diag_C2",
        ("threads200", 100): "diag_G",
        ("pool60", 100): "diag_C2",
        ("threads100", 200): "diag_T",
    }

    experiment = experiment_map.get((config, users))

    if experiment is None:
        return None

    path = results / experiment / config / f"monitor_u{users}_r{rep}.csv"

    return path if path.exists() else None


def fig_occupancy(results, out):
    cases = [("baseline", 100), ("threads200", 100), ("pool60", 100), ("threads100", 200)]
    fig, axes = plt.subplots(2, 2, figsize=(11, 6.5), sharex=True)
    for ax, (cfg, users) in zip(axes.ravel(), cases):
        path = find_monitor(results, cfg, users, 1)
        if path is None:
            ax.set_visible(False)
            continue
        m = pd.read_csv(path)
        ax.plot(m.t_s, m.pool_checked_out, label="connections in use")
        ax.axhline(m.pool_limit.iloc[0], color="tab:blue", ls="--", lw=0.8)
        ax.plot(m.t_s, m.threads_busy, label="worker threads busy", color="tab:orange")
        ax.axhline(m.threads_total.iloc[0], color="tab:orange", ls="--", lw=0.8)
        ax.set_title(f"{LABELS[cfg]}, {users} users (run 1)", fontsize=9)
        ax.grid(alpha=0.3)
    for ax in axes[1]:
        ax.set_xlabel("Seconds since server start")
    for ax in axes[:, 0]:
        ax.set_ylabel("Count")
    axes[0, 0].legend(fontsize=8)
    fig.suptitle("Connections and threads in use over time (dashed lines are the limits)")
    save(fig, out / "D5_resource_occupancy_over_time.png")


def condition_table(runs, out):
    g = runs.groupby(["config", "users"]).agg(
        runs=("rep", "count"), stalled_runs=("stalled", "sum"),
        throughput_min=("rps", "min"), throughput_max=("rps", "max"),
        pool_full_pct=("pool_pct_time_full", "mean"), threads_full_pct=("threads_pct_time_full", "mean"),
        threads_max_busy=("threads_max_busy", "max"),
        client_failures=("failures", "sum"), server_pool_errors=("server_pool_errors", "sum"),
    ).round(1).reset_index()
    g.to_csv(out / "condition_table.csv", index=False)
    print("saved", out / "condition_table.csv")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results")
    args = parser.parse_args()
    results = Path(args.results).resolve()
    out = results / "diag_figures"
    out.mkdir(parents=True, exist_ok=True)
    runs = load_runs(results)
    fig_collapse_probability(runs, out)
    fig_throughput_per_run(runs, out)
    fig_saturation(runs, out)
    fig_conditions(runs, out)
    fig_occupancy(results, out)
    condition_table(runs, out)


if __name__ == "__main__":
    main()