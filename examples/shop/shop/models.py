"""Data model for the example shop."""


class Product:
    """A sellable item."""

    def __init__(self, sku, name, price):
        self.sku = sku
        self.name = name
        self.price = price


class Customer:
    """A shop customer; tier drives discount rates."""

    def __init__(self, name, tier="standard"):
        self.name = name
        self.tier = tier


class Order:
    """A customer's order: a list of (product, quantity) items."""

    def __init__(self, customer, items):
        self.customer = customer
        self.items = items

    def subtotal(self):
        """Sum of line prices before discounts and tax."""
        return sum(product.price * qty for product, qty in self.items)


class ExpressOrder(Order):
    """An order with priority handling."""

    def subtotal(self):
        """Subtotal plus the express handling fee."""
        return super().subtotal() + 500
