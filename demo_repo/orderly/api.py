"""Service layer: the entry points a storefront or partner integration calls.

Each endpoint authenticates with :mod:`orderly.auth`, then composes the rest of the package:
catalog lookups, inventory reservation, checkout pricing, payment capture, persistence, receipts,
and audit. :func:`place_order` is the full happy path with compensation (stock release) if payment
fails.
"""
from orderly import audit, auth, catalog, customers, db, inventory, notifications, payments
from orderly.exceptions import OrderlyError
from orderly.models import Address, Order
from orderly.orders import checkout
from orderly.utils import make_order_id

_seq = 9000  # service-placed orders get ids above the make_order range


def _next_order_id() -> str:
    global _seq
    _seq += 1
    return make_order_id(_seq)


def place_order(api_key: str, lines: list[tuple[str, int]], *,
                shipping_method: str = "standard",
                address: Address | None = None,
                promo_code: str | None = None) -> dict:
    """Place an order for the key's customer: reserve stock, price, pay, persist, notify.

    ``lines`` is a list of ``(sku, quantity)`` pairs priced at today's catalog prices. Returns a
    summary dict with the order id, receipt id, and total. If payment fails, reserved stock is
    released and the error propagates.
    """
    principal = auth.require_scope(api_key, "orders:write")
    customer = customers.get_profile(principal["customer_id"])

    items = [catalog.line_item_for(sku, qty) for sku, qty in lines]
    order = Order(
        order_id=_next_order_id(),
        customer_id=customer["id"],
        items=items,
        shipping_address=address or Address.store_pickup(),
        shipping_method=shipping_method,
        promo_code=promo_code,
    )

    for item in items:
        inventory.reserve(item.sku, item.quantity)
    try:
        checkout(order)
        receipt_id = payments.capture(order)
    except OrderlyError:
        for item in items:
            inventory.release(item.sku, item.quantity)
        audit.record("order_failed", order_id=order.order_id, customer_id=customer["id"])
        raise

    db.save_order(order)
    customers.award_points(customer, customers.points_for_order(order.subtotal))
    notifications.send_receipt(order, customer)
    audit.record("order_placed", order_id=order.order_id, receipt_id=receipt_id,
                 total=order.total)
    return {"order_id": order.order_id, "receipt_id": receipt_id, "total": order.total}


def get_order(api_key: str, order_id: str) -> Order:
    """Fetch a stored order; requires the ``orders:read`` scope."""
    auth.require_scope(api_key, "orders:read")
    return db.get_order(order_id)


def order_history(api_key: str) -> list[Order]:
    """All stored orders for the key's customer, oldest first; requires ``orders:read``."""
    principal = auth.require_scope(api_key, "orders:read")
    return db.list_orders(principal["customer_id"])
