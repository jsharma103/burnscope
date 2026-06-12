"""Lightweight API-key authentication for orderly's service entry points.

Each API key maps to a customer id and a set of scopes. This is a stand-in for real authentication;
the pure pricing function :func:`orderly.orders.checkout` does not require auth, but a service layer
that places orders on a customer's behalf would call :func:`require_scope` first.
"""
from typing import Optional

API_KEYS = {
    "key-gold-001": {"customer_id": "cust-001", "scopes": ["orders:read", "orders:write"]},
    "key-std-002": {"customer_id": "cust-002", "scopes": ["orders:read"]},
}


class AuthError(Exception):
    """Raised when an API key is missing, unknown, or lacks a required scope."""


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
