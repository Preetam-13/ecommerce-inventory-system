# E-Commerce Order Management & Inventory API

A REST API for an online shop's catalog, cart, orders and inventory. Its main job is to **keep stock accurate and never oversell**, even when many customers check out at the same moment.

**Stack:** Python, FastAPI, PostgreSQL, SQLAlchemy 2.0, Redis, Docker, pytest, GitHub Actions

## Features

- **Auth:** registration and login with JWT tokens and bcrypt-hashed passwords
- **Role-based access:** customers shop; admins manage products and stock
- **Catalog:** pagination plus filters for category, price range, name search and in-stock items
- **Cart:** add, view and remove items, with a running total
- **Orders:** checkout reserves stock, confirm takes it out of stock, and cancel releases it
- **Inventory:** admins restock or write off units, and stock can never drop below what open orders have reserved
- **Caching:** product details are cached in Redis and cleared whenever price or stock changes
- **Errors:** every error returns the same JSON shape, `{"error": {"code", "message"}}`
- **Tests:** 22 tests, including 20 customers racing to buy 5 units

## How stock reservation works

Each product has `stock` (units on hand) and `reserved` (units held by orders not yet confirmed). `available = stock - reserved`.

```
checkout  ->  reserved += qty                (order status: reserved)
confirm   ->  stock -= qty, reserved -= qty  (order status: confirmed)
cancel    ->  reserved -= qty                (order status: cancelled)
```

Checkout reserves each item with one conditional SQL statement:

```sql
UPDATE products SET reserved = reserved + :qty
WHERE id = :id AND stock - reserved >= :qty
```

The database checks availability and reserves the units in one atomic step. If it changes 0 rows, the stock ran out and the whole checkout is rolled back. Three more safeguards:

1. **One transaction per checkout:** if any item is short, nothing is reserved and the cart is untouched.
2. **Consistent lock order:** items are reserved in product-id order, so two checkouts can't deadlock each other.
3. **Database constraints:** `CHECK (reserved <= stock)` and `CHECK (stock >= 0)` make the database itself reject any change that would oversell.

Order status changes use the same pattern (`... WHERE status = 'reserved'`), so an order can't be confirmed twice or confirmed and cancelled at once.

## Run it with Docker

Start Docker Desktop, then:

```bash
docker compose up --build
```

Open http://localhost:8001/docs for interactive API docs. To create an admin account:

```bash
docker compose exec api python -m app.create_admin admin@example.com "a-strong-password"
```

## Run it locally (without Docker)

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Without a `DATABASE_URL`, it uses a local SQLite file and caching is off. Copy `.env.example` to `.env` to use PostgreSQL and Redis instead.

## Tests

```bash
pytest                       # on a temporary SQLite database
```

To run them on PostgreSQL, which tests true concurrent transactions, start the database with `docker compose up -d db` and then run:

```bash
# PowerShell
$env:TEST_DATABASE_URL="postgresql+psycopg://shop:shop@localhost:5434/shop_test"; pytest
```

GitHub Actions runs the tests on SQLite and PostgreSQL and builds the Docker image on every push.

## API

| Method | Path | Who | What |
|---|---|---|---|
| POST | `/auth/register` | anyone | Create a customer account |
| POST | `/auth/login` | anyone | Get a JWT (email as username) |
| GET | `/auth/me` | user | Current user |
| GET | `/products` | anyone | List with `page`, `size`, `category`, `min_price`, `max_price`, `q`, `in_stock` |
| GET | `/products/{id}` | anyone | Product details (cached) |
| POST | `/products` | admin | Create product |
| PATCH | `/products/{id}` | admin | Update name, description, category or price |
| POST | `/products/{id}/stock` | admin | Restock (`change` > 0) or write off (`change` < 0) |
| GET | `/cart` | user | View cart |
| POST | `/cart/items` | user | Add to cart |
| DELETE | `/cart/items/{product_id}` | user | Remove from cart |
| POST | `/orders` | user | Check out and reserve stock |
| GET | `/orders` | user | My orders |
| GET | `/orders/{id}` | owner or admin | Order details |
| POST | `/orders/{id}/confirm` | owner or admin | Mark paid and remove stock |
| POST | `/orders/{id}/cancel` | owner or admin | Cancel and release stock |

## Project layout

```
app/
  main.py            app setup and routers
  config.py          settings from environment variables
  database.py        engine and sessions
  models.py          tables: users, products, cart_items, orders, order_items
  schemas.py         request and response validation
  security.py        password hashing and JWT
  deps.py            current user and admin checks
  cache.py           Redis cache (falls back to the database if Redis fails)
  errors.py          one error format for the whole API
  services/orders.py checkout, confirm and cancel logic
  routers/           auth, products, cart, orders
tests/               pytest suite, including the concurrency test
```

## Limitations and next steps

- Reservations don't expire yet. A scheduled job could cancel orders left unpaid for 15 minutes.
- Tables are created at startup. A production app would manage schema changes with Alembic migrations.
- `/confirm` stands in for payment. A real shop would call it from a payment provider's webhook.
