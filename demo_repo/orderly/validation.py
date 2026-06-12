"""Pre-checkout validation of orders.

:func:`validate_order` is the gate every order passes before pricing. It rejects structurally bad
orders (no items, non-positive quantities or prices, unknown shipping method, untaxable region) so
the pricing pipeline in :mod:`orderly.orders` can assume clean input.
"""
from orderly import config, utils
from orderly.exceptions import ValidationError
from orderly.models import Order


def validate_order(order: Order) -> None:
    """Raise :class:`ValidationError` if ``order`` is not safe to price.

    Checks, in order: the order has at least one line item; every quantity is a positive integer;
    every unit price is a positive finite amount; the shipping method exists; and the destination
    region has a configured tax rate.
    """
    if not order.items:
        raise ValidationError(f"order {order.order_id} has no line items")
    for item in order.items:
        if not isinstance(item.quantity, int) or item.quantity <= 0:
            raise ValidationError(
                f"order {order.order_id}: line {item.sku} has invalid quantity {item.quantity!r}"
            )
        if not utils.is_positive_amount(item.unit_price):
            raise ValidationError(
                f"order {order.order_id}: line {item.sku} has invalid unit price {item.unit_price!r}"
            )
    if order.shipping_method not in config.SHIPPING_RATES:
        raise ValidationError(
            f"order {order.order_id}: unknown shipping method {order.shipping_method!r}"
        )
    if order.shipping_address.region not in config.TAX_RATES:
        raise ValidationError(
            f"order {order.order_id}: no tax rate for region {order.shipping_address.region!r}"
        )
