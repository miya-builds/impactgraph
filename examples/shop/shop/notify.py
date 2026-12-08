"""Customer notifications."""


def format_receipt(customer, order):
    """Render a plain-text receipt."""
    return f"Receipt for {customer.name}: total {order.total} JPY"


def send_receipt(customer, order):
    """Send the receipt to the customer (prints, in this example)."""
    print(format_receipt(customer, order))
