"""20 customers try to buy the last 5 units at the same moment. Exactly 5 must succeed.

On SQLite, writes are serialized, so this mainly checks the logic. Run it on PostgreSQL
(TEST_DATABASE_URL) to test real concurrent transactions.
"""

import threading
from concurrent.futures import ThreadPoolExecutor

from app.errors import AppError
from app.models import CartItem, Order, Product, User
from app.services.orders import place_order

STOCK = 5
CUSTOMERS = 20


def test_no_overselling_under_concurrent_checkouts(session_factory):
    with session_factory() as db:
        product = Product(name="Limited Sneakers", category="shoes", price=4999, stock=STOCK, reserved=0)
        users = [User(email=f"user{i}@test.com", password_hash="x") for i in range(CUSTOMERS)]
        db.add_all([product, *users])
        db.flush()
        db.add_all(CartItem(user_id=u.id, product_id=product.id, quantity=1) for u in users)
        db.commit()
        product_id, user_ids = product.id, [u.id for u in users]

    start = threading.Barrier(CUSTOMERS)  # release every checkout at once

    def checkout(user_id):
        start.wait()
        with session_factory() as db:
            try:
                place_order(db, user_id)
                return "ok"
            except AppError as e:
                return e.code

    with ThreadPoolExecutor(max_workers=CUSTOMERS) as pool:
        results = list(pool.map(checkout, user_ids))

    assert results.count("ok") == STOCK
    assert results.count("insufficient_stock") == CUSTOMERS - STOCK

    with session_factory() as db:
        product = db.get(Product, product_id)
        assert (product.stock, product.reserved) == (STOCK, STOCK)
        assert db.query(Order).count() == STOCK
