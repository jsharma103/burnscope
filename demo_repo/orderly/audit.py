"""Append-only audit log of business events.

Every state-changing operation records what happened and to which order/customer. The log is an
in-memory list here; the point is the call sites — production would ship the same records to a
durable store.
"""
_EVENTS: list[dict] = []
_seq = 0


def record(event: str, **fields) -> dict:
    """Append an audit event and return it. ``fields`` carry the event-specific details."""
    global _seq
    _seq += 1
    entry = {"seq": _seq, "event": event, **fields}
    _EVENTS.append(entry)
    return entry


def recent(n: int = 20) -> list[dict]:
    """The most recent ``n`` events, newest last."""
    return _EVENTS[-n:]


def for_order(order_id: str) -> list[dict]:
    """All events recorded against a given order id, oldest first."""
    return [e for e in _EVENTS if e.get("order_id") == order_id]
