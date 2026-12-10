import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Project root = the folder that contains "app/"
BASE_DIR = Path(__file__).resolve().parent.parent

# The database location can be overridden with an environment variable.
# We will use this for tests (separate DB) and for load-test experiments.
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'products.db'}")

# SQLite objects are normally tied to the thread that created them.
# FastAPI runs endpoints in different threads, so we relax that check.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)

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