"""Shared exception hierarchy for orderly.

Every error the package raises derives from :class:`OrderlyError`, so service-layer callers can
catch one base type. Subclasses mark which subsystem rejected the request; the message carries the
specifics.
"""


class OrderlyError(Exception):
    """Base class for all errors raised by the orderly package."""


class ValidationError(OrderlyError):
    """Raised when an order fails pre-checkout validation (bad quantity, unknown region, ...)."""


class NotFoundError(OrderlyError, KeyError):
    """Raised when a requested customer, product, or order does not exist."""


class AuthError(OrderlyError):
    """Raised when an API key is missing, unknown, or lacks a required scope."""


class InventoryError(OrderlyError):
    """Raised when stock is insufficient to reserve the requested quantity."""


class PaymentError(OrderlyError):
    """Raised when a payment capture or refund is rejected."""
