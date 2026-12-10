import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Project root = the folder that contains "app/"
BASE_DIR = Path(__file__).resolve().parent.parent

# The database location can be overridden with an environment variable.
# We use this for tests (separate DB) and for load-test experiments.
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'products.db'}")

# SQLite objects are normally tied to the thread that created them.
# FastAPI runs endpoints in different threads, so we relax that check.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

# ---------------------------------------------------------------------------
# Optional overrides, used ONLY by the diagnostic experiments.
# When these environment variables are NOT set, SQLAlchemy's defaults apply
# (pool_size=5, max_overflow=10, pool_timeout=30 s). That is exactly the
# configuration used in the main experiment, so the main results stay valid.
# ---------------------------------------------------------------------------
engine_kwargs = {}
if os.getenv("POOL_SIZE") is not None:
    engine_kwargs["pool_size"] = int(os.environ["POOL_SIZE"])
if os.getenv("MAX_OVERFLOW") is not None:
    engine_kwargs["max_overflow"] = int(os.environ["MAX_OVERFLOW"])
if os.getenv("POOL_TIMEOUT") is not None:
    engine_kwargs["pool_timeout"] = float(os.environ["POOL_TIMEOUT"])

engine = create_engine(DATABASE_URL, connect_args=connect_args, **engine_kwargs)

# Optional: SQLite write-ahead-log journal mode (diagnostic experiments only).
if DATABASE_URL.startswith("sqlite") and os.getenv("SQLITE_WAL") == "1":

    @event.listens_for(engine, "connect")
    def _enable_wal(dbapi_connection, _connection_record):
        dbapi_connection.execute("PRAGMA journal_mode=WAL")


# Factory that creates a new Session each time we call SessionLocal()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    """Parent class for all database models."""
    pass


def get_db():
    """FastAPI dependency: give each request its own session, always close it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
