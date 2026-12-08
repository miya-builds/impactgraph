"""Stock keeping for the example shop."""

_STOCK = {"P-001": 12, "P-002": 3, "P-003": 40}


def check_stock(product, qty):
    """True when at least qty units of the product are available."""
    return _STOCK.get(product.sku, 0) >= qty


def reserve_stock(product, qty):
    """Reserve units for an order; raises when stock is insufficient."""
    if not check_stock(product, qty):
        raise ValueError(f"insufficient stock for {product.sku}")
    _STOCK[product.sku] -= qty
