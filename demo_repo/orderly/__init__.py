"""orderly — a tiny order-processing library.

Build orders with :func:`make_order` (or construct the models directly) and price them with
:func:`checkout`. Pricing flows subtotal -> discount -> rounded total; see ``orders.py``.
"""
from orderly.models import LineItem, Order
from orderly.orders import checkout, compute_subtotal, make_order

__all__ = ["LineItem", "Order", "checkout", "compute_subtotal", "make_order"]
