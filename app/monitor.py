"""Optional once-per-second sampler for diagnostic experiments.

Enabled only when the environment variable POOL_MONITOR_FILE is set.
Records how many database connections are checked out of the pool and how many
worker threads of FastAPI's thread pool are busy. When the variable is not set
(normal use and the main experiment) nothing runs.
"""
import asyncio
import csv
import os
import time

import anyio.to_thread

from app.database import engine


async def _sample_loop(path: str) -> None:
    limiter = anyio.to_thread.current_default_thread_limiter()
    # Pool capacity = pool_size + max_overflow (SQLAlchemy defaults: 5 + 10)
    pool_limit = engine.pool.size() + int(os.getenv("MAX_OVERFLOW", "10"))
    started = time.time()
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["t_s", "pool_checked_out", "pool_limit", "threads_busy", "threads_total"]
        )
        while True:
            writer.writerow(
                [
                    round(time.time() - started, 1),
                    engine.pool.checkedout(),
                    pool_limit,
                    int(limiter.borrowed_tokens),
                    int(limiter.total_tokens),
                ]
            )
            f.flush()
            await asyncio.sleep(1)


def start_monitor():
    path = os.getenv("POOL_MONITOR_FILE")
    if not path:
        return None
    return asyncio.get_running_loop().create_task(_sample_loop(path))
