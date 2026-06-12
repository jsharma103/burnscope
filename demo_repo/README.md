# orderly

A tiny order-processing library that prices customer carts.

## Architecture
- `orderly/models.py` — `Order` and `LineItem` dataclasses (the domain objects).
- `orderly/orders.py` — `checkout()`, the flow that computes subtotal → discount → total.
- `orderly/discounts.py` — discount rules (bulk-order discount; promo codes reserved).
- `orderly/utils.py` — shared helpers, including `round_currency` (the money-rounding policy).
- `orderly/db.py` — in-memory data store (customers, products, orders).
- `orderly/auth.py` — API-key authentication for the service layer.

## Tests
Run `pytest` from this directory. The suite in `tests/` asserts on customer-visible order totals.
