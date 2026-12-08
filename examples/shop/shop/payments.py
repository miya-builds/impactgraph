"""Payment handling for the example shop."""

from shop import pricing


def charge(order):
    """Charge an order; returns a receipt dict including the tax portion."""
    tax = pricing.calculate_tax(order.subtotal())
    return {"order_total": order.total, "tax": tax, "status": "paid"}


def refund(receipt):
    """Refund a previous charge in full."""
    return {"refunded": receipt["order_total"], "status": "refunded"}
