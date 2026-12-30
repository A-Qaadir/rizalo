from src.calc import add, subtract


def test_add_returns_sum() -> None:
    assert add(2, 3) == 5


def test_subtract_handles_order() -> None:
    assert subtract(10, 4) == 6
