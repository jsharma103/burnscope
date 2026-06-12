"""Sales-tax calculation by shipping region.

Tax is computed on the *discounted* merchandise value (the taxable base checkout passes in) using
the per-region rates in :mod:`orderly.config`. The raw product is returned un-rounded — checkout
rounds exactly once, at the end, through :func:`orderly.utils.round_currency`.
"""
from orderly import config
from orderly.exceptions import ValidationError


def rate_for_region(region: str) -> float:
    """Return the sales-tax rate for ``region``, or raise :class:`ValidationError` if unknown.

    Unknown regions are an error rather than a 0% default: silently skipping tax on a typo'd
    region code is the kind of bug that gets noticed by an auditor, not a test.
    """
    try:
        return config.TAX_RATES[region]
    except KeyError:
        raise ValidationError(f"no tax rate configured for region: {region!r}")


def sales_tax(taxable_amount: float, region: str) -> float:
    """Return the sales tax owed on ``taxable_amount`` for an order shipped to ``region``."""
    if taxable_amount <= 0:
        return 0.0
    return taxable_amount * rate_for_region(region)
