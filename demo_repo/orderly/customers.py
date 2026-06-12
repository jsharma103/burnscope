"""Customer profiles and loyalty status.

Wraps the raw customer records in :mod:`orderly.db` with the business questions the rest of the
package asks about a customer — most importantly whether they currently qualify for the loyalty
discount (see :mod:`orderly.discounts` for the rate applied).
"""
from orderly import db

# A customer must hold gold tier AND have banked at least this many points to earn the loyalty
# discount. The points minimum keeps brand-new gold upgrades from double-dipping on day one.
LOYALTY_MIN_POINTS = 500
LOYALTY_TIER = "gold"


def get_profile(customer_id: str) -> dict:
    """Return the customer profile for ``customer_id`` (raises NotFoundError if unknown)."""
    return db.get_customer(customer_id)


def qualifies_for_loyalty(profile: dict) -> bool:
    """True if this customer currently earns the loyalty discount on every order."""
    return (
        profile.get("tier") == LOYALTY_TIER
        and profile.get("loyalty_points", 0) >= LOYALTY_MIN_POINTS
    )


def points_for_order(subtotal: float) -> int:
    """Loyalty points earned by an order: one point per whole dollar of pre-tax spend."""
    return int(subtotal)


def award_points(profile: dict, points: int) -> dict:
    """Add earned points to a customer profile and return it (mutates the stored record)."""
    profile["loyalty_points"] = profile.get("loyalty_points", 0) + max(points, 0)
    return profile
