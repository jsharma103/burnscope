"""Stock tracking and reservation.

Stock levels are faked in-memory like the rest of :mod:`orderly.db`'s world. The service layer
reserves stock *before* taking payment and releases it if anything downstream fails; the pure
pricing path in :mod:`orderly.orders` never touches inventory.
"""
from orderly.exceptions import InventoryError

# Opening stock per SKU. SKUs absent from this table are made-to-order: never reserved, never out.
_STOCK = {
    "SKU-WIDGET": 500,
    "SKU-GADGET": 120,
    "SKU-GIZMO": 75,
    "SKU-DOODAD": 200,
    "SKU-SPROCKET": 36,
    "SKU-COG": 1000,
}


def available(sku: str) -> int | None:
    """Units on hand for ``sku``, or None if the SKU is made-to-order (untracked)."""
    return _STOCK.get(sku)


def check_available(sku: str, quantity: int) -> None:
    """Raise :class:`InventoryError` unless ``quantity`` units of ``sku`` can be promised."""
    on_hand = available(sku)
    if on_hand is not None and on_hand < quantity:
        raise InventoryError(f"insufficient stock for {sku}: want {quantity}, have {on_hand}")


def reserve(sku: str, quantity: int) -> None:
    """Take ``quantity`` units of ``sku`` out of stock (after a successful check)."""
    check_available(sku, quantity)
    if sku in _STOCK:
        _STOCK[sku] -= quantity


def release(sku: str, quantity: int) -> None:
    """Return ``quantity`` units of ``sku`` to stock (compensation for a failed order)."""
    if sku in _STOCK:
        _STOCK[sku] += quantity


def restock(sku: str, quantity: int) -> int:
    """Add received stock for a tracked SKU and return the new on-hand count."""
    _STOCK[sku] = _STOCK.get(sku, 0) + quantity
    return _STOCK[sku]
