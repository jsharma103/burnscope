"""orderly — a small order-processing library.

Build orders with :func:`make_order` (or construct the models directly) and price them with
:func:`checkout`. Pricing flows validation -> subtotal -> discount -> tax -> shipping -> rounded
total; see ``orders.py``. The service layer in ``api.py`` wraps the same flow with auth,
inventory, payment, and receipts.
"""
from orderly.models import Address, LineItem, Order
from orderly.orders import checkout, compute_subtotal, make_order

__all__ = ["Address", "LineItem", "Order", "checkout", "compute_subtotal", "make_order"]
