"""In-memory data store for orderly (a stand-in for a real database).

Persistence is faked with module-level dicts that reset per process. Production would back these
with an actual database, but the public access functions below are the interface the rest of the
package depends on, so they stay stable either way.
"""
from typing import Optional

from orderly.exceptions import NotFoundError
from orderly.models import Order

_CUSTOMERS = {
    "cust-001": {
        "id": "cust-001",
        "name": "Ada Lovelace",
        "email": "ada@example.com",
        "tier": "standard",
        "loyalty_points": 120,
    },
    "cust-002": {
        "id": "cust-002",
        "name": "Alan Turing",
        "email": "alan@example.com",
        "tier": "gold",
        "loyalty_points": 840,
    },
    "cust-003": {
        "id": "cust-003",
        "name": "Grace Hopper",
        "email": "grace@example.com",
        "tier": "gold",
        "loyalty_points": 310,
    },
    "cust-004": {
        "id": "cust-004",
        "name": "Edsger Dijkstra",
        "email": "edsger@example.com",
        "tier": "standard",
        "loyalty_points": 0,
    },
}

_PRODUCTS = {
    "SKU-WIDGET": {"sku": "SKU-WIDGET", "name": "Widget", "unit_price": 10.00},
    "SKU-GADGET": {"sku": "SKU-GADGET", "name": "Gadget", "unit_price": 33.75},
    "SKU-GIZMO": {"sku": "SKU-GIZMO", "name": "Gizmo", "unit_price": 4.45},
    "SKU-DOODAD": {"sku": "SKU-DOODAD", "name": "Doodad", "unit_price": 7.25},
    "SKU-SPROCKET": {"sku": "SKU-SPROCKET", "name": "Sprocket", "unit_price": 19.99},
    "SKU-COG": {"sku": "SKU-COG", "name": "Cog", "unit_price": 2.50},
}

_ORDERS: dict[str, Order] = {}


def get_customer(customer_id: str) -> dict:
    """Return the customer record for ``customer_id`` or raise :class:`NotFoundError`."""
    try:
        return _CUSTOMERS[customer_id]
    except KeyError:
        raise NotFoundError(f"no such customer: {customer_id}")


def get_product(sku: str) -> dict:
    """Return the product record for ``sku`` or raise :class:`NotFoundError`."""
    try:
        return _PRODUCTS[sku]
    except KeyError:
        raise NotFoundError(f"no such product: {sku}")


def all_products() -> list[dict]:
    """Return every product record (used by catalog browsing and reports)."""
    return list(_PRODUCTS.values())


def save_order(order: Order) -> Order:
    """Persist (overwrite) an order by its id and return it."""
    _ORDERS[order.order_id] = order
    return order


def get_order(order_id: str) -> Order:
    """Return a previously saved order or raise :class:`NotFoundError`."""
    try:
        return _ORDERS[order_id]
    except KeyError:
        raise NotFoundError(f"no such order: {order_id}")


def list_orders(customer_id: Optional[str] = None) -> list[Order]:
    """List saved orders, optionally filtered to a single customer."""
    orders = list(_ORDERS.values())
    if customer_id is not None:
        orders = [o for o in orders if o.customer_id == customer_id]
    return orders


def reset() -> None:
    """Clear all saved orders (test/setup helper; leaves seed customers and products intact)."""
    _ORDERS.clear()
