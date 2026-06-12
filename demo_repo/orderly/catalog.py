"""Product catalog lookups.

A thin querying layer over the product records in :mod:`orderly.db`: price lookups for order
building, and simple browse/search helpers for a storefront. Pricing logic does not live here —
the catalog only answers "what does one unit cost today".
"""
from orderly import db
from orderly.models import LineItem


def get_product(sku: str) -> dict:
    """Return the product record for ``sku`` (raises NotFoundError if unknown)."""
    return db.get_product(sku)


def price_of(sku: str) -> float:
    """Return the current unit price for ``sku``."""
    return db.get_product(sku)["unit_price"]


def line_item_for(sku: str, quantity: int) -> LineItem:
    """Build a :class:`LineItem` for ``quantity`` units of ``sku`` at today's catalog price."""
    product = db.get_product(sku)
    return LineItem(
        sku=product["sku"],
        name=product["name"],
        unit_price=product["unit_price"],
        quantity=quantity,
    )


def search(term: str) -> list[dict]:
    """Case-insensitive substring search over product names."""
    needle = term.lower()
    return [p for p in db.all_products() if needle in p["name"].lower()]


def under_price(limit: float) -> list[dict]:
    """All products whose unit price is at or below ``limit``, cheapest first."""
    hits = [p for p in db.all_products() if p["unit_price"] <= limit]
    return sorted(hits, key=lambda p: p["unit_price"])
