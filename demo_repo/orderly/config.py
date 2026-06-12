"""Static configuration for orderly: tax tables, shipping rates, and store identity.

These values would come from a settings service in production; for this library they are plain
module constants. Pricing *rules* (discount thresholds, loyalty tiers) live with their rule code in
:mod:`orderly.discounts` — this module only holds rates and tables that operations would tune.
"""

# Sales-tax rate by shipping region (US state code). Regions are looked up exactly; an order with
# a region missing from this table fails validation rather than silently charging 0% tax.
TAX_RATES = {
    "CA": 0.0725,
    "NY": 0.08875,
    "TX": 0.0625,
    "WA": 0.065,
    "OR": 0.0,  # Oregon has no state sales tax.
    "MT": 0.0,
    "NH": 0.0,
}

# Flat shipping price by method. "pickup" is collection at the flagship store and is always free.
SHIPPING_RATES = {
    "pickup": 0.0,
    "standard": 5.99,
    "express": 14.99,
    "overnight": 24.99,
}

# Standard shipping is waived once the pre-tax merchandise value reaches this amount.
FREE_SHIPPING_THRESHOLD = 75.00

# The flagship store, used as the default address for pickup orders.
STORE_NAME = "orderly Flagship"
STORE_ADDRESS = {
    "street": "410 SW Morrison St",
    "city": "Portland",
    "region": "OR",
    "postal_code": "97204",
}

# Sender identity for transactional email built by orderly.notifications.
RECEIPT_FROM = "receipts@orderly.example.com"
