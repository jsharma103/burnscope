"""Sales reporting over completed orders.

Read-only aggregations used by the back office: revenue summaries and product leaderboards. These
consume priced orders from :mod:`orderly.db` and never modify anything.
"""
from collections import defaultdict

from orderly import db
from orderly.models import Order


def completed_orders() -> list[Order]:
    """All orders that have been through checkout."""
    return [o for o in db.list_orders() if o.is_priced()]


def sales_summary() -> dict:
    """Aggregate revenue figures across all completed orders."""
    orders = completed_orders()
    revenue = sum(o.total for o in orders)
    discounts_given = sum(o.discount for o in orders)
    tax_collected = sum(o.tax for o in orders)
    return {
        "order_count": len(orders),
        "revenue": revenue,
        "discounts_given": discounts_given,
        "tax_collected": tax_collected,
        "average_order_value": revenue / len(orders) if orders else 0.0,
    }


def top_products(n: int = 5) -> list[tuple[str, int]]:
    """The ``n`` best-selling SKUs by units across completed orders, best first."""
    units: dict[str, int] = defaultdict(int)
    for order in completed_orders():
        for item in order.items:
            units[item.sku] += item.quantity
    ranked = sorted(units.items(), key=lambda kv: (-kv[1], kv[0]))
    return ranked[:n]


def revenue_by_customer() -> dict[str, float]:
    """Total spend per customer id across completed orders."""
    spend: dict[str, float] = defaultdict(float)
    for order in completed_orders():
        spend[order.customer_id] += order.total
    return dict(spend)
