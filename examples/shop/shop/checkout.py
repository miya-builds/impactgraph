"""Checkout flow: the entry point that ties the shop together."""

from shop import notify
from shop.orders import create_order
from shop.payments import charge


def checkout(customer, items):
    """Run the full checkout: order, payment, receipt."""
    order = create_order(customer, items)
    receipt = charge(order)
    notify.send_receipt(customer, order)
    return receipt
