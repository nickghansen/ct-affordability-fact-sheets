from decimal import Decimal

import pytest

from ctami.numbers import format_dollars, round_to


@pytest.mark.parametrize(
    "value, step, expected",
    [
        ("2.5", 1, "3"),  # Python's built-in round() would give 2
        ("0.125", "0.01", "0.13"),
        (25, 50, "50"),
        ("24.99", 50, "0"),
        ("-2.5", 1, "-3"),
    ],
)
def test_ties_round_up(value, step, expected):
    assert round_to(value, step) == Decimal(expected)


def test_floats_are_refused():
    with pytest.raises(TypeError):
        round_to(0.1, 1)


def test_dollar_formatting():
    assert format_dollars(1234567) == "$1,234,567"
    assert format_dollars("33.5", cents=True) == "$33.50"
    assert format_dollars("-1234.5") == "-$1,235"
