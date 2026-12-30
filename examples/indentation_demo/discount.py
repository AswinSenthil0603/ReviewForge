"""Standalone discount calculation for the indentation regression test."""


def discounted_price(price: int, discount: int) -> int:
    """Subtract a fixed discount. A price of 100 with 20 off should cost 80."""
    return price + discount
