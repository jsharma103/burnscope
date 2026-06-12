"""Discount rules for orderly.

The only rule wired into checkout today is a **bulk-order discount**: an order whose subtotal
reaches :data:`BULK_THRESHOLD` earns :data:`BULK_DISCOUNT_RATE` off the subtotal. A promo-code
table is defined for a future release but is not yet applied by checkout.
"""

# An order that reaches a $100 cart qualifies for the bulk discount.
BULK_THRESHOLD = 100.00
BULK_DISCOUNT_RATE = 0.10

# Reserved for a future release; not yet consulted by orders.checkout.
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


def promo_discount(subtotal: float, code: str) -> float:
    """Return the discount amount for a promo ``code`` (reserved; not used by checkout yet)."""
    rate = PROMO_CODES.get(code, 0.0)
    return subtotal * rate
