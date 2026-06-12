"""Transactional email for order events (receipts, refunds).

Messages are rendered to plain-text strings and appended to an in-memory outbox rather than sent.
Tests and the service layer can inspect the outbox; production would hand the same rendered
message to an email provider.
"""
from orderly import config, utils
from orderly.models import Order

_OUTBOX: list[dict] = []


def build_receipt_email(order: Order, customer: dict) -> str:
    """Render the plain-text receipt for a completed order."""
    lines = [
        f"From: {config.RECEIPT_FROM}",
        f"To: {customer['email']}",
        f"Subject: Your {config.STORE_NAME} receipt for {order.order_id}",
        "",
        f"Thanks for your order, {customer['name']}!",
        "",
    ]
    for item in order.items:
        lines.append(
            f"  {item.quantity} x {item.name} @ {utils.format_money(item.unit_price)}"
            f" = {utils.format_money(item.line_total)}"
        )
    lines += [
        "",
        f"  Subtotal: {utils.format_money(order.subtotal)}",
        f"  Discount: -{utils.format_money(order.discount)}",
        f"  Tax:      {utils.format_money(order.tax)}",
        f"  Shipping: {utils.format_money(order.shipping)}",
        f"  Total:    {utils.format_money(order.total)}",
    ]
    return "\n".join(lines)


def send_receipt(order: Order, customer: dict) -> dict:
    """Queue the receipt email for a completed order; returns the outbox entry."""
    entry = {
        "to": customer["email"],
        "order_id": order.order_id,
        "body": build_receipt_email(order, customer),
    }
    _OUTBOX.append(entry)
    return entry


def outbox() -> list[dict]:
    """All messages queued so far, oldest first."""
    return list(_OUTBOX)
