"""Order creation: reserves stock and prices the order."""

from shop import inventory, pricing
from shop.models import Order


def create_order(customer, items):
    """Create an order, reserving stock and computing the payable total."""
    for product, qty in items:
        inventory.reserve_stock(product, qty)
    order = Order(customer, items)
    order.total = pricing.apply_discount(order.subtotal(), customer)
    return order
