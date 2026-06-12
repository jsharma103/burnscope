"""Domain models for the orderly order-processing library.

An :class:`Order` is a collection of :class:`LineItem` objects belonging to a single customer.
Pricing fields (``subtotal``, ``discount``, ``total``) are left at zero until
:func:`orderly.orders.checkout` computes and fills them in.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class LineItem:
    """A single product line within an order.

    Attributes:
        sku: Stock-keeping unit identifying the product.
        name: Human-readable product name.
        unit_price: Price of one unit, in dollars.
        quantity: Number of units ordered (must be positive).
    """

    sku: str
    name: str
    unit_price: float
    quantity: int

    @property
    def line_total(self) -> float:
        """Undiscounted price for this line: ``unit_price * quantity``."""
        return self.unit_price * self.quantity


@dataclass
class Order:
    """A customer order.

    The pricing fields below are populated by :func:`orderly.orders.checkout`. Before checkout an
    order is ``pending`` with zeroed pricing; afterwards it is ``completed`` with the computed
    subtotal, discount, and final total.
    """

    order_id: str
    customer_id: str
    items: list[LineItem] = field(default_factory=list)
    subtotal: float = 0.0
    discount: float = 0.0
    total: float = 0.0
    status: str = "pending"

    def item_count(self) -> int:
        """Total quantity across all line items in the order."""
        return sum(item.quantity for item in self.items)

    def is_priced(self) -> bool:
        """True once checkout has run and the order has been marked completed."""
        return self.status == "completed"
