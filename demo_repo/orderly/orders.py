"""Order checkout flow — wires validation, customers, discounts, tax, and shipping together.

:func:`checkout` is the heart of the package: it validates the order, computes the subtotal,
applies the best discount for this customer, adds sales tax and shipping, rounds the final total
to currency precision, and marks the order complete. :func:`make_order` is a convenience builder
for a single-line order, used by callers and tests.
"""
import itertools

from orderly import audit, customers
from orderly.discounts import best_discount
from orderly.models import LineItem, Order
from orderly.shipping import shipping_cost
from orderly.tax import sales_tax
from orderly.utils import make_order_id, round_currency
from orderly.validation import validate_order

_seq = itertools.count(1)


def make_order(unit_price: float, qty: int, *, sku: str = "SKU-DEMO",
               name: str = "Demo Item", customer_id: str = "cust-001") -> Order:
    """Build an :class:`Order` containing a single line item.

    A small factory so callers (and tests) can construct an order without assembling LineItems by
    hand. Defaults model an in-store pickup at the Portland flagship (the default
    :class:`~orderly.models.Order` shipping fields). The order is returned ``pending``; call
    :func:`checkout` to price it.
    """
    item = LineItem(sku=sku, name=name, unit_price=unit_price, quantity=qty)
    return Order(order_id=make_order_id(next(_seq)), customer_id=customer_id, items=[item])


def compute_subtotal(order: Order) -> float:
    """Sum the undiscounted line totals of every item in the order."""
    return sum(item.line_total for item in order.items)


def checkout(order: Order) -> Order:
    """Price ``order`` and mark it complete.

    Steps:
        1. validate the order (items, quantities, shipping method, taxable region)
        2. subtotal  = sum of line totals
        3. discount  = best single discount for this customer (bulk / loyalty / promo)
        4. tax       = sales tax on the discounted merchandise value, by shipping region
        5. shipping  = method rate (pickup free; standard free over the threshold)
        6. total     = (subtotal - discount + tax + shipping), rounded to currency precision

    Returns the same :class:`Order` with ``subtotal``, ``discount``, ``tax``, ``shipping``,
    ``total`` and ``status`` populated.
    """
    validate_order(order)
    profile = customers.get_profile(order.customer_id)
    subtotal = compute_subtotal(order)
    discount = best_discount(subtotal, profile, order.promo_code)
    merchandise_value = subtotal - discount
    tax = sales_tax(merchandise_value, order.shipping_address.region)
    shipping = shipping_cost(order, merchandise_value)
    order.subtotal = subtotal
    order.discount = discount
    order.tax = tax
    order.shipping = shipping
    order.total = round_currency(merchandise_value + tax + shipping)
    order.status = "completed"
    audit.record("checkout", order_id=order.order_id, customer_id=order.customer_id,
                 total=order.total)
    return order
