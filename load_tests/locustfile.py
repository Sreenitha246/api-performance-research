import os
import random

from locust import HttpUser, between, task

# Configuration comes from environment variables so experiments stay reproducible.
SEED_SIZE = int(os.getenv("SEED_SIZE", "1000"))   # products with IDs 1..SEED_SIZE exist
WAIT_MIN = float(os.getenv("WAIT_MIN", "0.1"))    # think time (seconds)
WAIT_MAX = float(os.getenv("WAIT_MAX", "0.5"))

CATEGORIES = ["Stationery", "Electronics", "Books", "Grocery", "Toys"]


def random_payload():
    return {
        "name": f"Load Item {random.randint(1, 10**9)}",
        "description": "created by locust",
        "price": round(random.uniform(1, 1000), 2),
        "quantity": random.randint(0, 500),
        "category": random.choice(CATEGORIES),
    }


class ProductUser(HttpUser):
    """One simulated user of the Product API."""

    wait_time = between(WAIT_MIN, WAIT_MAX)

    def on_start(self):
        # IDs of products THIS user created, so it can delete only its own.
        self.my_ids = []

    @staticmethod
    def _check(resp, expected_status):
        if resp.status_code == expected_status:
            resp.success()
        else:
            resp.failure(f"HTTP {resp.status_code}")

    @task(2)
    def get_all_products(self):
        with self.client.get(
            "/products", params={"limit": 100}, name="/products", catch_response=True
        ) as resp:
            self._check(resp, 200)

    @task(5)
    def get_product_by_id(self):
        product_id = random.randint(1, SEED_SIZE)
        with self.client.get(
            f"/products/{product_id}", name="/products/[id]", catch_response=True
        ) as resp:
            self._check(resp, 200)

    @task(2)
    def create_product(self):
        with self.client.post(
            "/products", json=random_payload(), name="/products", catch_response=True
        ) as resp:
            if resp.status_code == 201:
                try:
                    self.my_ids.append(resp.json()["id"])
                    resp.success()
                except (ValueError, KeyError):
                    resp.failure("201 but invalid JSON body")
            else:
                resp.failure(f"HTTP {resp.status_code}")

    @task(1)
    def update_product(self):
        product_id = random.randint(1, SEED_SIZE)
        with self.client.put(
            f"/products/{product_id}",
            json=random_payload(),
            name="/products/[id]",
            catch_response=True,
        ) as resp:
            self._check(resp, 200)

    @task(1)
    def delete_product(self):
        if not self.my_ids:
            return  # nothing of ours to delete yet; no request is sent
        product_id = self.my_ids.pop()
        with self.client.delete(
            f"/products/{product_id}", name="/products/[id]", catch_response=True
        ) as resp:
            self._check(resp, 204)
