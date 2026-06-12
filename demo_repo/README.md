# orderly

A small order-processing library that prices customer carts and exposes a service layer for
placing orders.

## Architecture

Pricing pipeline (pure, no I/O) — `orders.checkout()` runs these in order:

- `orderly/validation.py` — pre-checkout checks (items, quantities, method, taxable region).
- `orderly/customers.py` — customer profiles and loyalty qualification.
- `orderly/discounts.py` — discount rules (bulk / loyalty / promo); best single rule wins.
- `orderly/tax.py` — sales tax on the discounted value, by shipping region.
- `orderly/shipping.py` — method rates, free-shipping rules.
- `orderly/utils.py` — shared helpers, including `round_currency` (the money-rounding policy).

Service layer and supporting modules:

- `orderly/api.py` — `place_order()` and friends: auth → inventory → checkout → payment → receipt.
- `orderly/models.py` — `Order`, `LineItem`, `Address` dataclasses (the domain objects).
- `orderly/db.py` — in-memory data store (customers, products, orders).
- `orderly/auth.py` / `inventory.py` / `payments.py` / `notifications.py` / `audit.py` /
  `reports.py` / `catalog.py` — API keys, stock, captures, receipts, event log, reporting, lookups.
- `orderly/config.py` — tax tables, shipping rates, store identity.
- `orderly/exceptions.py` — shared error hierarchy.

## Tests

Run `pytest` from this directory. The suite in `tests/` asserts on customer-visible order totals.
