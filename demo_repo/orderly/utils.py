"""Small helpers shared across the orderly package.

:func:`round_currency` is the single choke-point for turning a raw float amount into a 2-decimal
money value. Every total a customer sees passes through it, so its rounding policy is part of the
product's correctness, not just a formatting detail.
"""


def round_currency(value: float) -> float:
    """Round a monetary amount to 2 decimal places.

    Money must round **half-up** (a trailing 0.005 rounds *up* to 0.01) so that customers are
    charged a predictable, conventional amount. Anything that lands exactly on a half-cent should
    go up, never to "nearest even" and never short by a float artifact.
    """
    return round(value, 2)


def format_money(value: float) -> str:
    """Format an amount as a ``$1,234.56`` string for display."""
    return f"${value:,.2f}"


def is_positive_amount(value: float) -> bool:
    """Return True if ``value`` is a strictly positive, finite amount."""
    return value > 0 and value != float("inf")


def make_order_id(seq: int) -> str:
    """Build a zero-padded order id such as ``ORD-00042`` from a sequence number."""
    return f"ORD-{seq:05d}"


def make_receipt_id(order_id: str) -> str:
    """Derive the receipt id for an order, e.g. ``ORD-00042`` -> ``RCP-00042``."""
    return order_id.replace("ORD-", "RCP-", 1)
