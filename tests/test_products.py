import pytest

VALID = {
    "name": "Pen",
    "description": "Blue ink",
    "price": 9.99,
    "quantity": 50,
    "category": "Stationery",
}


def make(**changes):
    """A valid payload with some fields overridden."""
    return {**VALID, **changes}


def create(client, **changes):
    resp = client.post("/products", json=make(**changes))
    assert resp.status_code == 201, resp.text
    return resp.json()


def error_fields(resp):
    """Names of the fields that failed validation, from a 422 response."""
    return {err["loc"][-1] for err in resp.json()["detail"]}


# ---------------------------------------------------------------- health
def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


# ---------------------------------------------------------------- create
def test_create_product_success(client):
    resp = client.post("/products", json=VALID)
    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] == 1
    assert "created_at" in body
    for key, value in VALID.items():
        assert body[key] == value


def test_create_without_description_is_allowed(client):
    payload = {k: v for k, v in VALID.items() if k != "description"}
    resp = client.post("/products", json=payload)
    assert resp.status_code == 201
    assert resp.json()["description"] is None


def test_create_with_zero_quantity_is_allowed(client):
    resp = client.post("/products", json=make(quantity=0))
    assert resp.status_code == 201
    assert resp.json()["quantity"] == 0


# ------------------------------------------------------------------ list
def test_list_products_empty(client):
    resp = client.get("/products")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_products_returns_all(client):
    for i in range(3):
        create(client, name=f"P{i}")
    resp = client.get("/products")
    assert resp.status_code == 200
    assert [p["name"] for p in resp.json()] == ["P0", "P1", "P2"]


def test_list_pagination(client):
    for i in range(3):
        create(client, name=f"P{i}")
    assert len(client.get("/products", params={"limit": 2}).json()) == 2
    page = client.get("/products", params={"skip": 2, "limit": 10}).json()
    assert [p["name"] for p in page] == ["P2"]


def test_list_maximum_limit_allowed(client):
    assert client.get("/products", params={"limit": 1000}).status_code == 200


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 1001}, {"skip": -1}])
def test_list_invalid_pagination(client, params):
    assert client.get("/products", params=params).status_code == 422


# ------------------------------------------------------------- get by id
def test_get_existing_product(client):
    created = create(client)
    resp = client.get(f"/products/{created['id']}")
    assert resp.status_code == 200
    assert resp.json() == created


def test_get_nonexistent_product_returns_404(client):
    resp = client.get("/products/999")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_get_with_non_integer_id_returns_422(client):
    assert client.get("/products/abc").status_code == 422


# ---------------------------------------------------------------- update
def test_update_product(client):
    original = create(client)
    changes = make(name="Gel Pen", description="Black ink", price=14.5, quantity=40)
    resp = client.put(f"/products/{original['id']}", json=changes)
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["id"] == original["id"]
    assert updated["created_at"] == original["created_at"]
    assert updated["name"] == "Gel Pen"
    assert updated["price"] == 14.5
    # The change must be persisted, not just echoed back
    fetched = client.get(f"/products/{original['id']}").json()
    assert fetched["name"] == "Gel Pen"
    assert fetched["quantity"] == 40


def test_update_nonexistent_product_returns_404(client):
    assert client.put("/products/999", json=make()).status_code == 404


def test_update_with_invalid_price_returns_422(client):
    created = create(client)
    resp = client.put(f"/products/{created['id']}", json=make(price=-5))
    assert resp.status_code == 422
    assert "price" in error_fields(resp)


def test_update_with_missing_field_returns_422(client):
    created = create(client)
    payload = {k: v for k, v in VALID.items() if k != "category"}
    assert client.put(f"/products/{created['id']}", json=payload).status_code == 422


def test_validation_happens_before_database_lookup(client):
    # Product 999 does not exist AND the body is invalid: 422 wins over 404
    assert client.put("/products/999", json=make(price=-5)).status_code == 422


# ---------------------------------------------------------------- delete
def test_delete_product(client):
    created = create(client)
    resp = client.delete(f"/products/{created['id']}")
    assert resp.status_code == 204
    assert resp.content == b""
    assert client.get(f"/products/{created['id']}").status_code == 404


def test_delete_nonexistent_product_returns_404(client):
    assert client.delete("/products/999").status_code == 404


def test_delete_twice_returns_404_second_time(client):
    created = create(client)
    assert client.delete(f"/products/{created['id']}").status_code == 204
    assert client.delete(f"/products/{created['id']}").status_code == 404


# ------------------------------------------------- validation (negative)
@pytest.mark.parametrize("field", ["name", "price", "quantity", "category"])
def test_missing_required_field(client, field):
    payload = {k: v for k, v in VALID.items() if k != field}
    resp = client.post("/products", json=payload)
    assert resp.status_code == 422
    assert field in error_fields(resp)


def test_empty_body_reports_every_missing_field(client):
    resp = client.post("/products", json={})
    assert resp.status_code == 422
    assert error_fields(resp) == {"name", "price", "quantity", "category"}


@pytest.mark.parametrize("price", [0, -1, -0.01, "abc", None])
def test_invalid_price(client, price):
    resp = client.post("/products", json=make(price=price))
    assert resp.status_code == 422
    assert "price" in error_fields(resp)


@pytest.mark.parametrize("quantity", [-1, 5.5, "abc", None])
def test_invalid_quantity(client, quantity):
    resp = client.post("/products", json=make(quantity=quantity))
    assert resp.status_code == 422
    assert "quantity" in error_fields(resp)


@pytest.mark.parametrize("name", ["", "   ", "a" * 101])
def test_invalid_name(client, name):
    resp = client.post("/products", json=make(name=name))
    assert resp.status_code == 422
    assert "name" in error_fields(resp)


def test_empty_category(client):
    resp = client.post("/products", json=make(category=""))
    assert resp.status_code == 422
    assert "category" in error_fields(resp)


def test_malformed_json_returns_422(client):
    resp = client.post(
        "/products", content="{not valid json", headers={"Content-Type": "application/json"}
    )
    assert resp.status_code == 422


def test_invalid_request_does_not_write_to_database(client):
    client.post("/products", json=make(price=-5))
    assert client.get("/products").json() == []


# -------------------------------- documented behaviour (Pydantic "lax" mode)
def test_numeric_string_price_is_coerced(client):
    resp = client.post("/products", json=make(price="12.5"))
    assert resp.status_code == 201
    assert resp.json()["price"] == 12.5


def test_whole_number_float_quantity_is_coerced(client):
    resp = client.post("/products", json=make(quantity=5.0))
    assert resp.status_code == 201
    assert resp.json()["quantity"] == 5


def test_unknown_fields_are_ignored(client):
    resp = client.post("/products", json=make(color="red"))
    assert resp.status_code == 201
    assert "color" not in resp.json()