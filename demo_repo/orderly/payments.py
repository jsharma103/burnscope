"""Payment capture and refunds (a stand-in for a real payment gateway).

Captures are recorded in an in-memory ledger keyed by receipt id. Amounts are validated but no
real money moves; production would swap the bodies for gateway calls and keep the signatures.
"""
from orderly import utils
from orderly.exceptions import PaymentError
from orderly.models import Order

_LEDGER: dict[str, dict] = {}


def capture(order: Order) -> str:
    """Charge the order's total and return a receipt id.

    The order must already be priced by checkout (a zero or negative total is rejected — there is
    nothing legitimate to capture).
    """
    if not order.is_priced():
        raise PaymentError(f"order {order.order_id} has not been priced; run checkout first")
    if order.total <= 0:
        raise PaymentError(f"order {order.order_id} has non-positive total {order.total}")
    receipt_id = utils.make_receipt_id(order.order_id)
    _LEDGER[receipt_id] = {
        "receipt_id": receipt_id,
        "order_id": order.order_id,
        "customer_id": order.customer_id,
        "amount": order.total,
        "status": "captured",
    }
    return receipt_id


def refund(receipt_id: str, amount: float | None = None) -> dict:
    """Refund a captured payment, fully (default) or partially; returns the ledger entry."""
    try:
        entry = _LEDGER[receipt_id]
    except KeyError:
        raise PaymentError(f"no captured payment with receipt id {receipt_id}")
    refund_amount = entry["amount"] if amount is None else amount
    if refund_amount <= 0 or refund_amount > entry["amount"]:
        raise PaymentError(f"invalid refund amount {refund_amount} for {receipt_id}")
    entry["status"] = "refunded" if refund_amount == entry["amount"] else "partially_refunded"
    entry["refunded"] = refund_amount
    return entry


def ledger_entry(receipt_id: str) -> dict | None:
    """Return the ledger entry for a receipt id, or None if no such capture exists."""
    return _LEDGER.get(receipt_id)
