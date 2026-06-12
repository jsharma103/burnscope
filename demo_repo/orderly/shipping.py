"""Shipping cost rules.

Cost is a flat rate per method (see :mod:`orderly.config`), with two carve-outs: in-store pickup is
always free, and *standard* shipping is waived once the discounted merchandise value reaches the
free-shipping threshold. Express and overnight are never free — speed is what the customer is
paying for.
"""
from orderly import config
from orderly.exceptions import ValidationError
from orderly.models import Order


def known_methods() -> list[str]:
    """The shipping methods orders may use, in display order."""
    return list(config.SHIPPING_RATES)


def shipping_cost(order: Order, merchandise_value: float) -> float:
    """Return the shipping charge for ``order``.

    ``merchandise_value`` is the discounted, pre-tax value of the goods — the number the
    free-shipping threshold is measured against.
    """
    method = order.shipping_method
    try:
        rate = config.SHIPPING_RATES[method]
    except KeyError:
        raise ValidationError(f"unknown shipping method: {method!r}")
    if method == "standard" and merchandise_value >= config.FREE_SHIPPING_THRESHOLD:
        return 0.0
    return rate


def estimate_days(method: str) -> int:
    """Rough delivery estimate in business days for a shipping method."""
    estimates = {"pickup": 0, "standard": 5, "express": 2, "overnight": 1}
    return estimates.get(method, 5)
