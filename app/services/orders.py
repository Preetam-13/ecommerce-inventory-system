"""Checkout and order status changes.

How overselling is prevented
----------------------------
Reserving stock is a single conditional UPDATE:

    UPDATE products SET reserved = reserved + :qty
    WHERE id = :id AND stock - reserved >= :qty

The database checks availability and reserves it in one atomic step. If two customers buy the
last unit at the same moment, PostgreSQL makes the second UPDATE wait for the first to commit,
then re-checks the WHERE condition; it no longer matches, so 0 rows change and that checkout fails.
There is no gap between "check" and "update" for another request to slip into.

Each checkout runs in one transaction, so it is all-or-nothing: if any item is short, every
reservation made so far is rolled back and the cart is left untouched.
Products are reserved in product-id order so two checkouts always lock rows in the same order,
which avoids deadlocks.
"""

from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.errors import AppError, not_found
from app.models import ADMIN, CANCELLED, CONFIRMED, RESERVED, CartItem, Order, OrderItem, Product, User


def _reserve_stock(db: Session, product_id: int, quantity: int) -> bool:
    result = db.execute(
        update(Product)
        .where(Product.id == product_id, Product.stock - Product.reserved >= quantity)
        .values(reserved=Product.reserved + quantity)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def place_order(db: Session, user_id: int) -> Order:
    """Turn the user's cart into an order and reserve its stock."""
    rows = db.execute(
        select(CartItem, Product)
        .join(Product, CartItem.product_id == Product.id)
        .where(CartItem.user_id == user_id)
        .order_by(CartItem.product_id)
    ).all()
    if not rows:
        raise AppError(400, "cart_empty", "Your cart is empty")

    try:
        order = Order(user_id=user_id, status=RESERVED, total=Decimal("0"))
        for cart_item, product in rows:
            if not _reserve_stock(db, product.id, cart_item.quantity):
                raise AppError(409, "insufficient_stock", f"Not enough stock for {product.name}")
            order.items.append(
                OrderItem(product_id=product.id, quantity=cart_item.quantity, unit_price=product.price)
            )
            order.total += product.price * cart_item.quantity
            db.delete(cart_item)
        db.add(order)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return order


def get_order_for(db: Session, order_id: int, user: User) -> Order:
    """Customers see only their own orders; admins see all. Others get 404, not 403,
    so the API does not reveal which order ids exist."""
    order = db.get(Order, order_id)
    if order is None or (order.user_id != user.id and user.role != ADMIN):
        raise not_found("Order")
    return order


def _move_status(db: Session, order: Order, new_status: str) -> None:
    """Change status only if the order is still reserved. Doing it as a conditional UPDATE
    means confirming or cancelling twice at the same time can only succeed once."""
    result = db.execute(
        update(Order)
        .where(Order.id == order.id, Order.status == RESERVED)
        .values(status=new_status)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        db.refresh(order)
        raise AppError(409, "invalid_status", f"Order is already {order.status}")


def confirm_order(db: Session, order: Order) -> Order:
    """Payment succeeded: the reserved units leave the warehouse."""
    try:
        _move_status(db, order, CONFIRMED)
        for item in order.items:
            db.execute(
                update(Product)
                .where(Product.id == item.product_id)
                .values(stock=Product.stock - item.quantity, reserved=Product.reserved - item.quantity)
                .execution_options(synchronize_session=False)
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(order)
    return order


def cancel_order(db: Session, order: Order) -> Order:
    """Release the reserved units so other customers can buy them."""
    try:
        _move_status(db, order, CANCELLED)
        for item in order.items:
            db.execute(
                update(Product)
                .where(Product.id == item.product_id)
                .values(reserved=Product.reserved - item.quantity)
                .execution_options(synchronize_session=False)
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(order)
    return order
