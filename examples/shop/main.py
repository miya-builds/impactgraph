"""Demo entry point for the example shop."""

from shop.checkout import checkout
from shop.models import Customer, Product


def run():
    """Buy one of each demo product as a gold customer."""
    customer = Customer("Ada", tier="gold")
    items = [
        (Product("P-001", "Notebook", 1200), 2),
        (Product("P-003", "Pencil set", 450), 1),
    ]
    return checkout(customer, items)


if __name__ == "__main__":
    print(run())
