# Final Project — Dosa Restaurant REST API

## What It Does

This project provides a REST API backend for a dosa restaurant built with **FastAPI** and **SQLite**. It manages three core resources — **customers**, **items**, and **orders** — supporting full CRUD (Create, Read, Update, Delete) operations persisted in `db.sqlite`.

A database initialization script (`init_db.py`) initializes an empty `db.sqlite` database using relational constraints derived from the `example_orders.json` dataset used in the midterm project, and optionally seeds the sample orders with `--seed`.

## Design

### Project Structure

| File | Purpose |
|---|---|
| `init_db.py` | Creates an empty relational database in `db.sqlite` (optionally seeds from `example_orders.json` via `--seed`) |
| `main.py` | FastAPI application implementing CRUD endpoints backed by `db.sqlite` |
| `db.sqlite` | SQLite database file storing restaurant records |
| `example_orders.json` | Sample order dataset from the midterm project |
| `test_main.py` | Automated `pytest` suite verifying schema initialization and all CRUD endpoints |
| `requirements.txt` | Runtime Python package dependencies (`fastapi`, `uvicorn`) |
| `requirements-dev.txt` | Development/testing dependencies (`pytest`, `httpx`) |
| `README.md` | Project overview, design, and usage guide |

### Database Schema

The database normalizes raw order records into four tables with `PRAGMA foreign_keys = ON` enabled on every connection:

- **`customers`** — `id` (`INTEGER PRIMARY KEY`), `name` (`TEXT NOT NULL`), `phone` (`TEXT NOT NULL UNIQUE`)
- **`items`** — `id` (`INTEGER PRIMARY KEY`), `name` (`TEXT NOT NULL UNIQUE`), `price` (`REAL NOT NULL`)
- **`orders`** — `id` (`INTEGER PRIMARY KEY`), `timestamp` (`INTEGER NOT NULL`), `cust_id` (`INTEGER NOT NULL`, `FOREIGN KEY` referencing `customers(id)` with `ON DELETE CASCADE`), `notes` (`TEXT NOT NULL DEFAULT ''`)
- **`item_list`** — `id` (`INTEGER PRIMARY KEY`), `order_id` (`INTEGER NOT NULL`, `FOREIGN KEY` referencing `orders(id)` with `ON DELETE CASCADE`), `item_id` (`INTEGER NOT NULL`, `FOREIGN KEY` referencing `items(id)` with `ON DELETE CASCADE`)

Using a separate `item_list` join table with its own primary key preserves multiple quantities of the same menu item within a single order while maintaining strict referential integrity.

> **Schema Design Note:** Because `item_list` references `items(id)` with `ON DELETE CASCADE` and joins directly to `items` on read, deleting a menu item removes it from past orders and updating an item's price updates past order item details rather than snapshotting historical prices.

### API Architecture

- **Validation & OpenAPI Docs**: Request and response bodies use Pydantic models (`CustomerPayload`, `Customer`, `ItemPayload`, `Item`, `OrderPayload`, `Order`) so FastAPI validates inputs (including SQLite 64-bit signed integer bounds on IDs) and generates interactive Swagger documentation at `/docs`.
- **Database Connections**: A FastAPI dependency (`get_db`) opens a SQLite connection per request with foreign key enforcement enabled and closes it when the request completes.
- **Security & Error Handling**: All SQL statements use parameterized `?` placeholders to prevent SQL injection. Missing records or invalid foreign-key references return `404 Not Found`, duplicate `customers.phone` or `items.name` entries return `409 Conflict`, and invalid inputs return `422 Unprocessable Entity`.

### Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/customers` | Creates a customer given JSON (`name`, `phone`) |
| `GET` | `/customers` | Lists customers (supports `skip` and `limit`) |
| `GET` | `/customers/{id}` | Retrieves a customer by ID |
| `PUT` | `/customers/{id}` | Updates a customer by ID |
| `DELETE` | `/customers/{id}` | Deletes a customer by ID |
| `POST` | `/items` | Creates a menu item given JSON (`name`, `price`) |
| `GET` | `/items` | Lists menu items (supports `skip` and `limit`) |
| `GET` | `/items/{id}` | Retrieves a menu item by ID |
| `PUT` | `/items/{id}` | Updates a menu item by ID |
| `DELETE` | `/items/{id}` | Deletes a menu item by ID |
| `POST` | `/orders` | Creates an order given JSON (`cust_id`, `items`, optional `notes`, `timestamp`) |
| `GET` | `/orders` | Lists orders (supports `skip` and `limit`) |
| `GET` | `/orders/{id}` | Retrieves an order and its line items by ID |
| `PUT` | `/orders/{id}` | Updates an order and its line items by ID |
| `DELETE` | `/orders/{id}` | Deletes an order by ID |

## How to Use It

### 1. Setup Environment

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Initialize the Database

Create an empty database with relational constraints:

```bash
python init_db.py
```

Or seed the database with sample records from `example_orders.json`:

```bash
python init_db.py --seed
```

Optional flags:
- `--seed` populates the database using the orders JSON file
- `--db <path>` specifies a custom SQLite output path (default: `db.sqlite`)
- `--orders <path>` specifies a custom JSON orders file (default: `example_orders.json`)

### 3. Run the API Server

```bash
uvicorn main:app --reload
```

Open the interactive API documentation in your browser at:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

### 4. Example Requests

Create a customer:

```bash
curl -X POST http://127.0.0.1:8000/customers \
  -H "Content-Type: application/json" \
  -d '{"name": "Ryan", "phone": "609-555-0124"}'
```

Create an item:

```bash
curl -X POST http://127.0.0.1:8000/items \
  -H "Content-Type: application/json" \
  -d '{"name": "Masala Dosa", "price": 10.95}'
```

Create an order:

```bash
curl -X POST http://127.0.0.1:8000/orders \
  -H "Content-Type: application/json" \
  -d '{"cust_id": 1, "items": [1, 2], "notes": "extra spicy"}'
```

Retrieve, update, or delete by ID:

```bash
curl http://127.0.0.1:8000/orders/1
curl -X PUT http://127.0.0.1:8000/customers/1 \
  -H "Content-Type: application/json" \
  -d '{"name": "Damodhar", "phone": "732-555-5509"}'
curl -X DELETE http://127.0.0.1:8000/orders/1
```

### 5. Run Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```
