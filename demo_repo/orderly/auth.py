"""Lightweight API-key authentication for orderly's service entry points.

Each API key maps to a customer id and a set of scopes. This is a stand-in for real
authentication; the pure pricing function :func:`orderly.orders.checkout` does not require auth,
but the service layer in :mod:`orderly.api` calls :func:`require_scope` before acting on a
customer's behalf.
"""
from typing import Optional

from orderly.exceptions import AuthError

API_KEYS = {
    "key-ada-001": {"customer_id": "cust-001", "scopes": ["orders:read", "orders:write"]},
    "key-alan-002": {"customer_id": "cust-002", "scopes": ["orders:read", "orders:write"]},
    "key-grace-003": {"customer_id": "cust-003", "scopes": ["orders:read"]},
    "key-backoffice": {"customer_id": None, "scopes": ["orders:read", "reports:read"]},
}


def verify_api_key(api_key: Optional[str]) -> dict:
    """Resolve an API key to its principal record, or raise :class:`AuthError`.

    The returned principal is a dict with ``customer_id`` and ``scopes`` keys.
    """
    if not api_key:
        raise AuthError("missing API key")
    principal = API_KEYS.get(api_key)
    if principal is None:
        raise AuthError("unknown API key")
    return principal


def has_scope(principal: dict, scope: str) -> bool:
    """Return True if ``principal`` carries ``scope``."""
    return scope in principal.get("scopes", [])


def require_scope(api_key: Optional[str], scope: str) -> dict:
    """Verify the key and assert it carries ``scope``; return the principal or raise.

    This is the single guard a service endpoint calls before mutating a customer's orders.
    """
    principal = verify_api_key(api_key)
    if not has_scope(principal, scope):
        raise AuthError(f"key lacks required scope: {scope}")
    return principal
