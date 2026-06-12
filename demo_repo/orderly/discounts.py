"""Discount rules for orderly.

Three rules exist today: a **bulk-order discount** for carts whose subtotal reaches
:data:`BULK_THRESHOLD`, a **loyalty discount** for qualifying gold-tier customers (see
:mod:`orderly.customers`), and **promo codes**. Checkout applies the single best rule via
:func:`best_discount` — discounts never stack.
"""
from orderly import customers

# An order that reaches a $100 cart qualifies for the bulk discount.
BULK_THRESHOLD = 100.00
BULK_DISCOUNT_RATE = 0.10

# Rate for customers who qualify under orderly.customers.qualifies_for_loyalty.
LOYALTY_DISCOUNT_RATE = 0.05

# Active promo codes and their rates. A code not in this table is simply ignored.
PROMO_CODES = {
    "WELCOME5": 0.05,
    "LOYAL10": 0.10,
}


def bulk_discount(subtotal: float) -> float:
    """Return the bulk discount amount for a given subtotal.

    An order that *reaches* :data:`BULK_THRESHOLD` (i.e. a cart of $100 or more) qualifies for
    :data:`BULK_DISCOUNT_RATE` off its subtotal. Smaller orders get nothing.
    """
    if subtotal > BULK_THRESHOLD:
        return subtotal * BULK_DISCOUNT_RATE
    return 0.0


def loyalty_discount(subtotal: float, profile: dict) -> float:
    """Return the loyalty discount amount for a qualifying customer, else 0."""
    if customers.qualifies_for_loyalty(profile):
        return subtotal * LOYALTY_DISCOUNT_RATE
    return 0.0


def promo_discount(subtotal: float, code: str | None) -> float:
    """Return the discount amount for a promo ``code`` (unknown or absent codes give 0)."""
    if not code:
        return 0.0
    rate = PROMO_CODES.get(code, 0.0)
    return subtotal * rate


def best_discount(subtotal: float, profile: dict, promo_code: str | None = None) -> float:
    """Return the largest single discount this order qualifies for.

    Rules never stack: the customer gets whichever one of bulk, loyalty, or promo is worth the
    most. With no qualifying rule the result is 0.0.
    """
    return max(
        bulk_discount(subtotal),
        loyalty_discount(subtotal, profile),
        promo_discount(subtotal, promo_code),
    )
