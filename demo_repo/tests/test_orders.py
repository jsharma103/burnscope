"""End-to-end tests for the orderly checkout flow.

Each test asserts on the customer-visible order *total*. They deliberately do not probe individual
helpers, so a failure points at ``checkout()`` rather than a specific line — localizing the cause
means reading the pricing pipeline.
"""
from orderly.orders import checkout, make_order


def test_no_discount_under_threshold():
    # A $30 cart is below the bulk threshold: no discount, so the total is just the subtotal.
    total = checkout(make_order(unit_price=10.00, qty=3)).total
    assert total == 30.00


def test_bulk_discount_at_threshold():
    # A cart that reaches exactly $100 should earn the 10% bulk discount -> $90.00.
    total = checkout(make_order(unit_price=10.00, qty=10)).total
    assert total == 90.00


def test_rounding_half_up():
    # $33.75 x 3 = $101.25; 10% off = $91.125, which must round half-up to $91.13.
    total = checkout(make_order(unit_price=33.75, qty=3)).total
    assert total == 91.13
