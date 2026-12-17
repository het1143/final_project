import json
import sqlite3

from fastapi.testclient import TestClient
import pytest

import init_db
import main


# Test fixtures
@pytest.fixture(name="client")
def api_client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_db.sqlite"
    sample_orders = [
        {
            "timestamp": 1702219784,
            "name": "Damodhar",
            "phone": "732-555-5509",
            "items": [
                {"name": "Cheese Madurai Masala Dosa", "price": 13.95},
                {"name": "Onion Chilli Masala Dosa", "price": 11.95},
                {"name": "Cheese Madurai Masala Dosa", "price": 13.95},
            ],
            "notes": "extra spicy",
        }
    ]
    orders_file = tmp_path / "orders.json"
    orders_file.write_text(json.dumps(sample_orders), encoding="utf-8")

    init_db.init_db(db_path=test_db, orders_path=orders_file, seed=True)
    monkeypatch.setattr(main, "DB_PATH", test_db)

    with TestClient(main.app) as test_client:
        yield test_client


# Database initialization tests
def test_init_db_default_is_empty(tmp_path):
    db_path = tmp_path / "empty.sqlite"
    init_db.init_db(db_path=db_path)

    conn = sqlite3.connect(db_path)
    try:
        for table in ("customers", "items", "orders", "item_list"):
            count = conn.execute(f"SELECT COUNT(*) FROM {table};").fetchone()[0]
            assert count == 0
    finally:
        conn.close()


def test_init_db_seeded_from_example_orders(tmp_path):
    db_path = tmp_path / "seeded.sqlite"
    init_db.init_db(
        db_path=db_path, orders_path=init_db.DEFAULT_ORDERS_PATH, seed=True
    )

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        assert conn.execute("SELECT COUNT(*) FROM customers;").fetchone()[0] == 30
        assert conn.execute("SELECT COUNT(*) FROM items;").fetchone()[0] == 19
        assert conn.execute("SELECT COUNT(*) FROM orders;").fetchone()[0] == 10000
        assert conn.execute("SELECT COUNT(*) FROM item_list;").fetchone()[0] == 30096
        assert conn.execute("PRAGMA foreign_key_check;").fetchall() == []
    finally:
        conn.close()


# Customer CRUD tests
def test_customer_crud(client):
    create_res = client.post(
        "/customers", json={"name": "Ryan", "phone": "609-555-0124"}
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["name"] == "Ryan"
    assert created["phone"] == "609-555-0124"
    cust_id = created["id"]

    get_res = client.get(f"/customers/{cust_id}")
    assert get_res.status_code == 200
    assert get_res.json() == created

    update_res = client.put(
        f"/customers/{cust_id}",
        json={"name": "Ryan Updated", "phone": "609-555-9999"},
    )
    assert update_res.status_code == 200
    assert update_res.json() == {
        "id": cust_id,
        "name": "Ryan Updated",
        "phone": "609-555-9999",
    }

    delete_res = client.delete(f"/customers/{cust_id}")
    assert delete_res.status_code == 200
    assert client.get(f"/customers/{cust_id}").status_code == 404


def test_customer_validation_and_uniqueness(client):
    assert client.get("/customers/9999").status_code == 404
    assert client.get("/customers/99999999999999999999999").status_code == 422
    assert client.get("/customers/-99999999999999999999999").status_code == 422
    assert (
        client.put(
            "/customers/9999", json={"name": "X", "phone": "123"}
        ).status_code
        == 404
    )
    assert client.delete("/customers/9999").status_code == 404
    assert (
        client.post("/customers", json={"name": "   ", "phone": "123"}).status_code
        == 422
    )

    # Duplicate phone number should conflict on create and update
    dup_create = client.post(
        "/customers", json={"name": "Clone", "phone": "732-555-5509"}
    )
    assert dup_create.status_code == 409

    other = client.post(
        "/customers", json={"name": "Tom", "phone": "609-555-2301"}
    ).json()
    dup_update = client.put(
        f"/customers/{other['id']}",
        json={"name": "Tom", "phone": "732-555-5509"},
    )
    assert dup_update.status_code == 409


# Item CRUD tests
def test_item_crud(client):
    create_res = client.post("/items", json={"name": "Masala Dosa", "price": 10.95})
    assert create_res.status_code == 201
    created = create_res.json()
    item_id = created["id"]

    get_res = client.get(f"/items/{item_id}")
    assert get_res.status_code == 200
    assert get_res.json() == created

    update_res = client.put(
        f"/items/{item_id}", json={"name": "Butter Masala Dosa", "price": 12.95}
    )
    assert update_res.status_code == 200
    assert update_res.json() == {
        "id": item_id,
        "name": "Butter Masala Dosa",
        "price": 12.95,
    }

    delete_res = client.delete(f"/items/{item_id}")
    assert delete_res.status_code == 200
    assert client.get(f"/items/{item_id}").status_code == 404


def test_item_validation_and_uniqueness(client):
    assert client.get("/items/9999").status_code == 404
    assert client.get("/items/99999999999999999999999").status_code == 422
    assert (
        client.put("/items/9999", json={"name": "X", "price": 5.0}).status_code == 404
    )
    assert client.delete("/items/9999").status_code == 404
    assert client.post("/items", json={"name": "Bad", "price": -1.0}).status_code == 422

    # Duplicate item name should conflict on create and update
    dup_create = client.post(
        "/items", json={"name": "Cheese Madurai Masala Dosa", "price": 15.0}
    )
    assert dup_create.status_code == 409

    other = client.post("/items", json={"name": "Sada Dosa", "price": 9.95}).json()
    dup_update = client.put(
        f"/items/{other['id']}",
        json={"name": "Cheese Madurai Masala Dosa", "price": 9.95},
    )
    assert dup_update.status_code == 409


# Order CRUD and relational constraint tests
def test_order_crud_and_cascade(client):
    seeded = client.get("/orders/1")
    assert seeded.status_code == 200
    assert len(seeded.json()["items"]) == 3

    create_res = client.post(
        "/orders",
        json={
            "cust_id": 1,
            "items": [1, 2, 1],
            "notes": "less oil",
            "timestamp": 1700000000,
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    order_id = created["id"]
    assert created["cust_id"] == 1
    assert created["notes"] == "less oil"
    assert created["timestamp"] == 1700000000
    assert [item["id"] for item in created["items"]] == [1, 2, 1]

    update_res = client.put(
        f"/orders/{order_id}",
        json={"cust_id": 1, "items": [2], "notes": "extra chutney"},
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["timestamp"] == 1700000000
    assert updated["notes"] == "extra chutney"
    assert [item["id"] for item in updated["items"]] == [2]

    delete_res = client.delete(f"/orders/{order_id}")
    assert delete_res.status_code == 200
    assert client.get(f"/orders/{order_id}").status_code == 404

    # Deleting customer cascades to remaining orders
    assert client.delete("/customers/1").status_code == 200
    assert client.get("/orders/1").status_code == 404


def test_order_foreign_key_and_bounds_validation(client):
    assert client.get("/orders/9999").status_code == 404
    assert client.get("/orders/99999999999999999999999").status_code == 422
    assert (
        client.post(
            "/orders", json={"cust_id": 99999999999999999999999, "items": [1]}
        ).status_code
        == 422
    )
    assert (
        client.post("/orders", json={"cust_id": 9999, "items": [1]}).status_code
        == 404
    )
    assert (
        client.post("/orders", json={"cust_id": 1, "items": [9999]}).status_code
        == 404
    )
    assert (
        client.put(
            "/orders/9999", json={"cust_id": 1, "items": [1]}
        ).status_code
        == 404
    )
    assert client.delete("/orders/9999").status_code == 404


def test_list_endpoints(client):
    assert client.get("/").status_code == 200
    assert len(client.get("/customers").json()) == 1
    assert len(client.get("/items").json()) == 2
    assert len(client.get("/orders").json()) == 1
