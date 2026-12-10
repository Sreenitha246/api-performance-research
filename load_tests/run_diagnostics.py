"""Diagnostic load-test experiments (separate from the main experiment).

Runs the same Locust workload as the main experiment, but:
  * can change ONE server setting per configuration (connection-pool size, WAL),
  * records connection-pool / thread-pool usage inside the server (once per second),
  * records CPU usage of the server, of Locust and of the whole machine,
  * keeps every configuration in its own sub-folder.

Run order is interleaved (for each repetition: for each user level: for each
configuration) so that slow drift of the machine does not favour one configuration.
"""
import argparse
import csv
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import httpx
import psutil

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "results" / "seed" / "seed.db"
WORK_DB = ROOT / "results" / "work" / "diagnostic.db"
HOST = "127.0.0.1"

# Environment variables each configuration sets on the server.
# Unset variables mean SQLAlchemy's defaults (pool_size=5, max_overflow=10, timeout=30 s).
CONFIGS = {
    "baseline": {},                                           # 5 + 10 = 15 connections
    "pool30": {"POOL_SIZE": "20", "MAX_OVERFLOW": "10"},      # 30 connections
    "pool60": {"POOL_SIZE": "40", "MAX_OVERFLOW": "20"},      # 60 connections (> 40 worker threads)
    "wal": {"SQLITE_WAL": "1"},                               # default pool, WAL journal mode
    "threads200": {"THREAD_TOKENS": "200"},                   # default pool (15), 200 worker threads
}


def count_rows(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    finally:
        conn.close()


def server_is_up(base_url):
    try:
        return httpx.get(f"{base_url}/health", timeout=1).status_code == 200
    except httpx.HTTPError:
        return False


def wait_for_server(base_url, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server_is_up(base_url):
            return True
        time.sleep(0.3)
    return False


def restore_db():
    WORK_DB.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-journal", "-wal", "-shm"):
        leftover = Path(str(WORK_DB) + suffix)
        if leftover.exists():
            leftover.unlink()
    shutil.copy2(SEED, WORK_DB)


def locust_command():
    candidate = Path(sys.executable).parent / "locust"
    return [str(candidate)] if candidate.exists() else [sys.executable, "-m", "locust"]


def sample_resources(path, server_pid, locust_pid, stop):
    """Once per second: machine-wide CPU %, server CPU %, Locust CPU %.

    Per-process values: 100 means one full CPU core. Machine-wide: 100 means all cores.
    """
    server = psutil.Process(server_pid)
    locust = psutil.Process(locust_pid)
    psutil.cpu_percent(None)          # the first call only primes the counters
    server.cpu_percent(None)
    locust.cpu_percent(None)
    started = time.time()
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["t_s", "system_cpu_pct", "server_cpu_pct", "locust_cpu_pct"])
        while not stop.wait(1.0):
            try:
                row = [round(time.time() - started, 1), psutil.cpu_percent(None),
                       server.cpu_percent(None), locust.cpu_percent(None)]
            except psutil.NoSuchProcess:
                break
            writer.writerow(row)
            f.flush()


def run_one(config, users, rep, args, base_url, seed_size):
    tag = f"u{users}_r{rep}"
    cfg_dir = Path(args.out).resolve() / config
    (cfg_dir / "logs").mkdir(parents=True, exist_ok=True)

    restore_db()
    rows_before = count_rows(WORK_DB)

    env = os.environ.copy()
    for name in ("POOL_SIZE", "MAX_OVERFLOW", "POOL_TIMEOUT", "SQLITE_WAL", "THREAD_TOKENS"):
        env.pop(name, None)                       # never inherit stray settings
    env.update(CONFIGS[config])
    env["DATABASE_URL"] = f"sqlite:///{WORK_DB}"
    env["SEED_SIZE"] = str(seed_size)
    env["WAIT_MIN"] = str(args.wait_min)
    env["WAIT_MAX"] = str(args.wait_max)
    env["POOL_MONITOR_FILE"] = str(cfg_dir / f"monitor_{tag}.csv")

    log_path = cfg_dir / "logs" / f"server_{tag}.log"
    started = datetime.now().isoformat(timespec="seconds")
    with open(log_path, "w") as log_file:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app",
             "--host", HOST, "--port", str(args.port), "--log-level", "warning"],
            cwd=ROOT, env=env, stdout=log_file, stderr=subprocess.STDOUT,
        )
        try:
            if not wait_for_server(base_url):
                raise RuntimeError(f"Server did not start. See {log_path}")
            cmd = locust_command() + [
                "-f", str(ROOT / "load_tests" / "locustfile.py"),
                "--headless", "-u", str(users), "-r", str(users),
                "-t", f"{args.duration}s", "--host", base_url,
                "--csv", str(cfg_dir / tag), "--reset-stats", "--only-summary",
                "--exit-code-on-error", "0",
            ]
            locust = subprocess.Popen(cmd, cwd=ROOT, env=env)
            stop = threading.Event()
            sampler = threading.Thread(
                target=sample_resources,
                args=(cfg_dir / f"resources_{tag}.csv", server.pid, locust.pid, stop),
                daemon=True,
            )
            sampler.start()
            returncode = locust.wait()
            stop.set()
            sampler.join(timeout=5)
            if returncode != 0:
                raise RuntimeError(f"Locust exited with code {returncode}")
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()

    if not (cfg_dir / f"{tag}_stats.csv").exists():
        raise RuntimeError(f"Locust produced no stats file for {config}/{tag}")
    return {
        "config": config, "tag": tag, "users": users, "repetition": rep,
        "duration_s": args.duration, "started": started,
        "rows_before": rows_before, "rows_after": count_rows(WORK_DB),
    }


def environment_info(args):
    packages = ["fastapi", "uvicorn", "sqlalchemy", "pydantic", "httpx",
                "locust", "pandas", "psutil", "pytest"]
    return {
        "python": platform.python_version(), "os": platform.platform(),
        "cpu_count": os.cpu_count(),
        "packages": {p: version(p) for p in packages},
        "uvicorn_workers": 1,
        "settings": vars(args),
        "configs": {name: CONFIGS[name] for name in args.configs},
    }


def main():
    parser = argparse.ArgumentParser(description="Run diagnostic load-test experiments.")
    parser.add_argument("--configs", nargs="+", default=["baseline"], choices=sorted(CONFIGS))
    parser.add_argument("--users", type=int, nargs="+", required=True)
    parser.add_argument("--duration", type=int, default=60, help="seconds per run")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--wait-min", type=float, default=0.1)
    parser.add_argument("--wait-max", type=float, default=0.5)
    parser.add_argument("--cooldown", type=int, default=5)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--out", required=True, help="output folder, e.g. results/diag_A")
    args = parser.parse_args()

    if not SEED.exists():
        sys.exit("Seed DB missing. Run: python load_tests/seed_db.py")
    out_dir = Path(args.out).resolve()
    if out_dir.exists() and any(out_dir.rglob("*_stats.csv")):
        sys.exit(f"{out_dir} already contains results. Use a new --out folder.")
    out_dir.mkdir(parents=True, exist_ok=True)
    base_url = f"http://{HOST}:{args.port}"
    if server_is_up(base_url):
        sys.exit(f"A server is already running on port {args.port}. Stop it first.")

    seed_size = count_rows(SEED)
    total = len(args.configs) * len(args.users) * args.repeats
    runs, n = [], 0
    for rep in range(1, args.repeats + 1):
        for users in args.users:
            for config in args.configs:
                n += 1
                print(f"\n=== Run {n}/{total}: config={config}, users={users}, rep={rep} ===")
                runs.append(run_one(config, users, rep, args, base_url, seed_size))
                (out_dir / "experiment_metadata.json").write_text(
                    json.dumps({"environment": environment_info(args), "runs": runs}, indent=2))
                time.sleep(args.cooldown)
    print(f"\nDone. Results in {out_dir}")


if __name__ == "__main__":
    main()
