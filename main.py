from contextlib import asynccontextmanager
from pathlib import Path
import sqlite3
import time
from typing import Annotated

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Path as ApiPath,
    Query,
    status,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator

from init_db import create_tables

DB_PATH = Path(__file__).resolve().parent / "db.sqlite"
SQLITE_INT_MIN = -(2**63)
SQLITE_INT_MAX = 2**63 - 1

ResourceId = Annotated[
    int,
    ApiPath(alias="id", ge=SQLITE_INT_MIN, le=SQLITE_INT_MAX),
]
SqliteInt = Annotated[int, Field(ge=SQLITE_INT_MIN, le=SQLITE_INT_MAX)]


# Request and response models
class CustomerPayload(BaseModel):
    name: str = Field(..., min_length=1)
    phone: str = Field(..., min_length=1)

    model_config = ConfigDict(
        json_schema_extra={"example": {"name": "Ryan", "phone": "609-555-0124"}}
    )

    @field_validator("name", "phone")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be blank")
        return cleaned


class Customer(BaseModel):
    id: int
    name: str
    phone: str


class ItemPayload(BaseModel):
    name: str = Field(..., min_length=1)
    price: float = Field(..., ge=0)

    model_config = ConfigDict(
        json_schema_extra={"example": {"name": "Masala Dosa", "price": 10.95}}
    )

    @field_validator("name")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be blank")
        return cleaned


class Item(BaseModel):
    id: int
    name: str
    price: float


class OrderPayload(BaseModel):
    cust_id: SqliteInt
    items: list[SqliteInt] = Field(default_factory=list)
    notes: str | None = ""
    timestamp: SqliteInt | None = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "cust_id": 1,
                "items": [1, 2],
                "notes": "extra spicy",
                "timestamp": 1702219784,
            }
        }
    )


class Order(BaseModel):
    id: int
    timestamp: int
    cust_id: int
    notes: str
    items: list[Item]


# Database connection and query helpers
def open_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def ensure_schema(conn: sqlite3.Connection) -> None:
    table_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'customers';"
    ).fetchone()
    if not table_exists:
        create_tables(conn.cursor())
        conn.commit()


def get_db():
    conn = open_connection()
    try:
        yield conn
    finally:
        conn.close()


def fetch_row_or_404(
    conn: sqlite3.Connection, query: str, params: tuple, detail: str
) -> dict:
    row = conn.execute(query, params).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)
    return dict(row)


def execute_unique_write(
    conn: sqlite3.Connection, query: str, params: tuple, conflict_detail: str
) -> int | None:
    try:
        cursor = conn.execute(query, params)
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=conflict_detail
        ) from exc


def build_order_response(conn: sqlite3.Connection, order_row: dict) -> dict:
    item_rows = conn.execute(
        """
        SELECT i.id, i.name, i.price
        FROM item_list il
        JOIN items i ON il.item_id = i.id
        WHERE il.order_id = ?
        ORDER BY il.id;
        """,
        (order_row["id"],),
    ).fetchall()
    return {
        "id": order_row["id"],
        "timestamp": order_row["timestamp"],
        "cust_id": order_row["cust_id"],
        "notes": order_row["notes"],
        "items": [dict(row) for row in item_rows],
    }


def validate_order_references(
    conn: sqlite3.Connection, cust_id: int, item_ids: list[int]
) -> None:
    fetch_row_or_404(
        conn,
        "SELECT id FROM customers WHERE id = ?;",
        (cust_id,),
        "Customer not found",
    )
    for item_id in set(item_ids):
        fetch_row_or_404(
            conn,
            "SELECT id FROM items WHERE id = ?;",
            (item_id,),
            f"Item {item_id} not found",
        )


def insert_order_items(
    conn: sqlite3.Connection, order_id: int, item_ids: list[int]
) -> None:
    if item_ids:
        conn.executemany(
            "INSERT INTO item_list (order_id, item_id) VALUES (?, ?);",
            [(order_id, item_id) for item_id in item_ids],
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    conn = open_connection()
    try:
        ensure_schema(conn)
    finally:
        conn.close()
    yield


app = FastAPI(title="Dosa Restaurant API", lifespan=lifespan)


@app.get("/")
def read_root():
    return {"message": "Dosa Restaurant API"}


# Customer endpoints
@app.post("/customers", response_model=Customer, status_code=status.HTTP_201_CREATED)
def create_customer(
    customer: CustomerPayload, conn: sqlite3.Connection = Depends(get_db)
):
    customer_id = execute_unique_write(
        conn,
        "INSERT INTO customers (name, phone) VALUES (?, ?);",
        (customer.name, customer.phone),
        "Customer with this phone number already exists",
    )
    return {"id": customer_id, "name": customer.name, "phone": customer.phone}


@app.get("/customers", response_model=list[Customer])
def list_customers(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT id, name, phone FROM customers ORDER BY id LIMIT ? OFFSET ?;",
        (limit, skip),
    ).fetchall()
    return [dict(row) for row in rows]


@app.get("/customers/{id}", response_model=Customer)
def get_customer(
    customer_id: ResourceId, conn: sqlite3.Connection = Depends(get_db)
):
    return fetch_row_or_404(
        conn,
        "SELECT id, name, phone FROM customers WHERE id = ?;",
        (customer_id,),
        "Customer not found",
    )


@app.put("/customers/{id}", response_model=Customer)
def update_customer(
    customer_id: ResourceId,
    customer: CustomerPayload,
    conn: sqlite3.Connection = Depends(get_db),
):
    fetch_row_or_404(
        conn,
        "SELECT id FROM customers WHERE id = ?;",
        (customer_id,),
        "Customer not found",
    )
    execute_unique_write(
        conn,
        "UPDATE customers SET name = ?, phone = ? WHERE id = ?;",
        (customer.name, customer.phone, customer_id),
        "Customer with this phone number already exists",
    )
    return {"id": customer_id, "name": customer.name, "phone": customer.phone}


@app.delete("/customers/{id}")
def delete_customer(
    customer_id: ResourceId, conn: sqlite3.Connection = Depends(get_db)
):
    fetch_row_or_404(
        conn,
        "SELECT id FROM customers WHERE id = ?;",
        (customer_id,),
        "Customer not found",
    )
    conn.execute("DELETE FROM customers WHERE id = ?;", (customer_id,))
    conn.commit()
    return {"detail": "Customer deleted"}


# Item endpoints
@app.post("/items", response_model=Item, status_code=status.HTTP_201_CREATED)
def create_item(item: ItemPayload, conn: sqlite3.Connection = Depends(get_db)):
    item_id = execute_unique_write(
        conn,
        "INSERT INTO items (name, price) VALUES (?, ?);",
        (item.name, item.price),
        "Item with this name already exists",
    )
    return {"id": item_id, "name": item.name, "price": item.price}


@app.get("/items", response_model=list[Item])
def list_items(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT id, name, price FROM items ORDER BY id LIMIT ? OFFSET ?;",
        (limit, skip),
    ).fetchall()
    return [dict(row) for row in rows]


@app.get("/items/{id}", response_model=Item)
def get_item(item_id: ResourceId, conn: sqlite3.Connection = Depends(get_db)):
    return fetch_row_or_404(
        conn,
        "SELECT id, name, price FROM items WHERE id = ?;",
        (item_id,),
        "Item not found",
    )


@app.put("/items/{id}", response_model=Item)
def update_item(
    item_id: ResourceId,
    item: ItemPayload,
    conn: sqlite3.Connection = Depends(get_db),
):
    fetch_row_or_404(
        conn, "SELECT id FROM items WHERE id = ?;", (item_id,), "Item not found"
    )
    execute_unique_write(
        conn,
        "UPDATE items SET name = ?, price = ? WHERE id = ?;",
        (item.name, item.price, item_id),
        "Item with this name already exists",
    )
    return {"id": item_id, "name": item.name, "price": item.price}


@app.delete("/items/{id}")
def delete_item(item_id: ResourceId, conn: sqlite3.Connection = Depends(get_db)):
    fetch_row_or_404(
        conn, "SELECT id FROM items WHERE id = ?;", (item_id,), "Item not found"
    )
    conn.execute("DELETE FROM items WHERE id = ?;", (item_id,))
    conn.commit()
    return {"detail": "Item deleted"}


# Order endpoints
@app.post("/orders", response_model=Order, status_code=status.HTTP_201_CREATED)
def create_order(order: OrderPayload, conn: sqlite3.Connection = Depends(get_db)):
    validate_order_references(conn, order.cust_id, order.items)
    order_timestamp = (
        order.timestamp if order.timestamp is not None else int(time.time())
    )
    order_notes = order.notes or ""
    cursor = conn.execute(
        "INSERT INTO orders (timestamp, cust_id, notes) VALUES (?, ?, ?);",
        (order_timestamp, order.cust_id, order_notes),
    )
    order_id = cursor.lastrowid
    insert_order_items(conn, order_id, order.items)
    conn.commit()

    order_row = fetch_row_or_404(
        conn,
        "SELECT id, timestamp, cust_id, notes FROM orders WHERE id = ?;",
        (order_id,),
        "Order not found",
    )
    return build_order_response(conn, order_row)


@app.get("/orders", response_model=list[Order])
def list_orders(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        """
        SELECT id, timestamp, cust_id, notes
        FROM orders
        ORDER BY id
        LIMIT ? OFFSET ?;
        """,
        (limit, skip),
    ).fetchall()
    return [build_order_response(conn, dict(row)) for row in rows]


@app.get("/orders/{id}", response_model=Order)
def get_order(order_id: ResourceId, conn: sqlite3.Connection = Depends(get_db)):
    order_row = fetch_row_or_404(
        conn,
        "SELECT id, timestamp, cust_id, notes FROM orders WHERE id = ?;",
        (order_id,),
        "Order not found",
    )
    return build_order_response(conn, order_row)


@app.put("/orders/{id}", response_model=Order)
def update_order(
    order_id: ResourceId,
    order: OrderPayload,
    conn: sqlite3.Connection = Depends(get_db),
):
    existing = fetch_row_or_404(
        conn,
        "SELECT id, timestamp FROM orders WHERE id = ?;",
        (order_id,),
        "Order not found",
    )
    validate_order_references(conn, order.cust_id, order.items)
    order_timestamp = (
        order.timestamp if order.timestamp is not None else existing["timestamp"]
    )
    order_notes = order.notes or ""
    conn.execute(
        "UPDATE orders SET timestamp = ?, cust_id = ?, notes = ? WHERE id = ?;",
        (order_timestamp, order.cust_id, order_notes, order_id),
    )
    conn.execute("DELETE FROM item_list WHERE order_id = ?;", (order_id,))
    insert_order_items(conn, order_id, order.items)
    conn.commit()

    order_row = fetch_row_or_404(
        conn,
        "SELECT id, timestamp, cust_id, notes FROM orders WHERE id = ?;",
        (order_id,),
        "Order not found",
    )
    return build_order_response(conn, order_row)


@app.delete("/orders/{id}")
def delete_order(order_id: ResourceId, conn: sqlite3.Connection = Depends(get_db)):
    fetch_row_or_404(
        conn, "SELECT id FROM orders WHERE id = ?;", (order_id,), "Order not found"
    )
    conn.execute("DELETE FROM orders WHERE id = ?;", (order_id,))
    conn.commit()
    return {"detail": "Order deleted"}
