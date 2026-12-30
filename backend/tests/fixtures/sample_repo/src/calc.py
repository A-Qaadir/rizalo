"""Tiny module intentionally containing one real bug."""


def add(a: int, b: int) -> int:
    return a + b


def subtract(a: int, b: int) -> int:
    # Bug: operand order is swapped. Covered by test_subtract_handles_order.
    return b - a
