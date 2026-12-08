"""Pricing rules: discounts and tax. Many modules depend on this one."""


def calculate_tax(amount):
    """Consumption tax (10%) on an amount, rounded down."""
    return int(amount * 0.10)


def _discount_rate(customer):
    if customer.tier == "gold":
        return 0.20
    if customer.tier == "silver":
        return 0.10
    return 0.0


def apply_discount(amount, customer):
    """Apply the customer's tier discount, then add tax."""
    discounted = amount * (1 - _discount_rate(customer))
    return int(discounted) + calculate_tax(int(discounted))
