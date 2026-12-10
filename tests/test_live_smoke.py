import os

import httpx
import pytest

BASE_URL = os.getenv("LIVE_API_URL")

pytestmark = pytest.mark.skipif(
    not BASE_URL, reason="set LIVE_API_URL to test a running server"
)


def test_live_crud_cycle():
    payload = {
        "name": "Live Pen",
        "description": "smoke test",
        "price": 5.0,
        "quantity": 1,
        "category": "Stationery",
    }
    with httpx.Client(base_url=BASE_URL, timeout=10) as client:
        assert client.get("/health").status_code == 200

        created = client.post("/products", json=payload)
        assert created.status_code == 201
        product_id = created.json()["id"]

        assert client.get(f"/products/{product_id}").status_code == 200
        assert client.put(f"/products/{product_id}", json={**payload, "price": 6.0}).status_code == 200
        assert client.delete(f"/products/{product_id}").status_code == 204
        assert client.get(f"/products/{product_id}").status_code == 404