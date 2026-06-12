"""Order checkout flow — wires models, discounts, and rounding together.

:func:`checkout` is the heart of the package: it computes an order's subtotal, applies the bulk
discount, rounds the final total to currency precision, and marks the order complete.
:func:`make_order` is a convenience builder for a single-line order, used by callers and tests.
"""
import itertools

from orderly.discounts import bulk_discount
from orderly.models import LineItem, Order
from orderly.utils import make_order_id, round_currency

_seq = itertools.count(1)


def make_order(unit_price: float, qty: int, *, sku: str = "SKU-DEMO",
               name: str = "Demo Item", customer_id: str = "cust-001") -> Order:
    """Build an :class:`Order` containing a single line item.

    A small factory so callers (and tests) can construct an order without assembling LineItems by
    hand. The order is returned ``pending``; call :func:`checkout` to price it.
    """
    item = LineItem(sku=sku, name=name, unit_price=unit_price, quantity=qty)
    return Order(order_id=make_order_id(next(_seq)), customer_id=customer_id, items=[item])


def compute_subtotal(order: Order) -> float:
    """Sum the undiscounted line totals of every item in the order."""
    return sum(item.line_total for item in order.items)


def checkout(order: Order) -> Order:
    """Price ``order`` and mark it complete.

    Steps:
        1. subtotal  = sum of line totals
        2. discount  = bulk discount on the subtotal (if it qualifies)
        3. total     = (subtotal - discount), rounded to currency precision

    Returns the same :class:`Order` with ``subtotal``, ``discount``, ``total`` and ``status``
    populated.
    """
    subtotal = compute_subtotal(order)
    discount = bulk_discount(subtotal)
    order.subtotal = subtotal
    order.discount = discount
    order.total = round_currency(subtotal - discount)
    order.status = "completed"
    return order
