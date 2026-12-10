"""Create a deterministic seed database with product IDs 1..SIZE."""
import argparse
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SEED_PATH = ROOT / "results" / "seed" / "seed.db"
CATEGORIES = ["Stationery", "Electronics", "Books", "Grocery", "Toys"]


def main():
    parser = argparse.ArgumentParser(description="Create the seed database.")
    parser.add_argument("--size", type=int, default=1000, help="number of products")
    args = parser.parse_args()

    SEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    if SEED_PATH.exists():
        SEED_PATH.unlink()

    # Must be set BEFORE importing the app modules (database.py reads it at import time)
    os.environ["DATABASE_URL"] = f"sqlite:///{SEED_PATH}"
    from app import models
    from app.database import Base, SessionLocal, engine

    Base.metadata.create_all(bind=engine)
    rng = random.Random(42)  # fixed seed -> identical data every time

    with SessionLocal() as db:
        db.add_all(
            [
                models.Product(
                    name=f"Seed Product {i}",
                    description=f"Seed description {i}",
                    price=round(rng.uniform(1, 1000), 2),
                    quantity=rng.randint(0, 500),
                    category=rng.choice(CATEGORIES),
                )
                for i in range(1, args.size + 1)
            ]
        )
        db.commit()
    engine.dispose()
    print(f"Seed database created: {SEED_PATH} ({args.size} products)")


if __name__ == "__main__":
    main()
