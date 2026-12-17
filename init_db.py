import argparse
import json
from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "db.sqlite"
DEFAULT_ORDERS_PATH = BASE_DIR / "example_orders.json"


def create_tables(cursor):
    # Reset tables in dependency order before recreating schema
    cursor.execute("DROP TABLE IF EXISTS item_list;")
    cursor.execute("DROP TABLE IF EXISTS orders;")
    cursor.execute("DROP TABLE IF EXISTS items;")
    cursor.execute("DROP TABLE IF EXISTS customers;")

    cursor.execute(
        """
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            phone TEXT NOT NULL UNIQUE
        );
        """
    )
    cursor.execute(
        """
        CREATE TABLE items (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            price REAL NOT NULL
        );
        """
    )
    cursor.execute(
        """
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            timestamp INTEGER NOT NULL
                DEFAULT (CAST(strftime('%s', 'now') AS INTEGER)),
            cust_id INTEGER NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            FOREIGN KEY (cust_id) REFERENCES customers(id) ON DELETE CASCADE
        );
        """
    )
    cursor.execute(
        """
        CREATE TABLE item_list (
            id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL,
            item_id INTEGER NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
        );
        """
    )


def seed_orders(cursor, orders):
    # Populate normalized tables from raw order records
    customer_ids = {}
    item_ids = {}
    order_items = []

    for order in orders:
        phone = order["phone"]
        if phone not in customer_ids:
            cursor.execute(
                "INSERT INTO customers (name, phone) VALUES (?, ?);",
                (order["name"], phone),
            )
            customer_ids[phone] = cursor.lastrowid

        cursor.execute(
            "INSERT INTO orders (timestamp, cust_id, notes) VALUES (?, ?, ?);",
            (order["timestamp"], customer_ids[phone], order.get("notes") or ""),
        )
        order_id = cursor.lastrowid

        for item in order["items"]:
            item_name = item["name"]
            if item_name not in item_ids:
                cursor.execute(
                    "INSERT INTO items (name, price) VALUES (?, ?);",
                    (item_name, item["price"]),
                )
                item_ids[item_name] = cursor.lastrowid

            order_items.append((order_id, item_ids[item_name]))

    cursor.executemany(
        "INSERT INTO item_list (order_id, item_id) VALUES (?, ?);",
        order_items,
    )


def init_db(db_path=DEFAULT_DB_PATH, orders_path=DEFAULT_ORDERS_PATH, seed=False):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        cursor = conn.cursor()
        create_tables(cursor)

        if seed and orders_path is not None:
            with open(orders_path, "r", encoding="utf-8") as file:
                orders = json.load(file)
            seed_orders(cursor, orders)

        conn.commit()
        conn.execute("VACUUM;")
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(
        description="Initialize the dosa restaurant SQLite database."
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help="Path to the SQLite database file",
    )
    parser.add_argument(
        "--orders",
        type=Path,
        default=DEFAULT_ORDERS_PATH,
        help="Path to the JSON file containing initial orders",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Populate the database with orders from the JSON file",
    )
    args = parser.parse_args()

    init_db(db_path=args.db, orders_path=args.orders, seed=args.seed)
    print(f"Initialized database at {args.db}")


if __name__ == "__main__":
    main()
