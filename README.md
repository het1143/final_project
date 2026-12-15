# Final Project — Dosa Restaurant REST API

## What It Does

This project provides a REST API backend for a dosa restaurant built with **FastAPI** and **SQLite**. It manages three core resources — **customers**, **items**, and **orders** — supporting full CRUD (Create, Read, Update, Delete) operations persisted in `db.sqlite`.

A database initialization script (`init_db.py`) builds the relational schema with primary and foreign key constraints and populates `db.sqlite` from the `example_orders.json` dataset used in the midterm project.

## Design

### Project Structure

| File | Purpose |
|---|---|
| `init_db.py` | Creates relational tables with primary/foreign keys and seeds `db.sqlite` from `example_orders.json` |
| `main.py` | FastAPI application implementing CRUD endpoints backed by `db.sqlite` |
| `db.sqlite` | SQLite database file storing restaurant records |
| `example_orders.json` | Sample order dataset used to initialize the database |
| `test_main.py` | Automated `pytest` suite verifying schema initialization and all CRUD endpoints |
| `requirements.txt` | Python package dependencies |
| `README.md` | Project overview, design, and usage guide |

### Database Schema

The database normalizes raw order records into four tables with `PRAGMA foreign_keys = ON` enabled on every connection:

- **`customers`** — `id` (`INTEGER PRIMARY KEY`), `name` (`TEXT NOT NULL`), `phone` (`TEXT NOT NULL`)
- **`items`** — `id` (`INTEGER PRIMARY KEY`), `name` (`TEXT NOT NULL`), `price` (`REAL NOT NULL`)
- **`orders`** — `id` (`INTEGER PRIMARY KEY`), `timestamp` (`INTEGER NOT NULL`), `cust_id` (`INTEGER NOT NULL`, `FOREIGN KEY` referencing `customers(id)` with `ON DELETE CASCADE`), `notes` (`TEXT NOT NULL DEFAULT ''`)
- **`item_list`** — `id` (`INTEGER PRIMARY KEY`), `order_id` (`INTEGER NOT NULL`, `FOREIGN KEY` referencing `orders(id)` with `ON DELETE CASCADE`), `item_id` (`INTEGER NOT NULL`, `FOREIGN KEY` referencing `items(id)` with `ON DELETE CASCADE`)

Using a separate `item_list` join table with its own primary key preserves multiple quantities of the same menu item within a single order while maintaining strict referential integrity.

### API Architecture

- **Validation & OpenAPI Docs**: Request and response bodies use Pydantic models (`CustomerPayload`, `Customer`, `ItemPayload`, `Item`, `OrderPayload`, `Order`) so FastAPI automatically validates payloads and generates interactive Swagger documentation at `/docs`.
- **Database Connections**: A FastAPI dependency (`get_db`) opens a SQLite connection per request with foreign key enforcement enabled and closes it when the request completes.
- **Security & Error Handling**: All SQL statements use parameterized `?` placeholders to prevent SQL injection. Missing records or invalid foreign-key references return `404 Not Found`, and invalid input returns `422 Unprocessable Entity`.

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

```bash
python init_db.py
```

Optional flags:
- `--empty` creates the relational tables without inserting sample data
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
pytest -v
```
