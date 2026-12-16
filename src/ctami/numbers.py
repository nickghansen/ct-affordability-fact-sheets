"""Exact arithmetic, rounding and number formatting.

Everything uses Decimal and rounds half up (0.5 goes up). Floats are refused
because they cannot represent most decimal amounts exactly.
"""

from decimal import ROUND_HALF_UP, Decimal


def to_decimal(value: Decimal | int | str) -> Decimal:
    """Convert an int or numeric text to an exact Decimal. Floats are an error."""
    if isinstance(value, (bool, float)):
        raise TypeError(f"refusing {type(value).__name__} {value!r}: pass Decimal, int or str")
    result = Decimal(value)
    if not result.is_finite():
        raise ValueError(f"not a finite number: {value!r}")
    return result


def round_to(value: Decimal | int | str, step: Decimal | int | str) -> Decimal:
    """Round to the nearest multiple of step, with ties going up (away from zero)."""
    step = to_decimal(step)
    if step <= 0:
        raise ValueError("step must be positive")
    multiples = (to_decimal(value) / step).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return multiples * step


def store_percent(value: Decimal) -> Decimal:
    """Round a percent to 0.0001 for the data tables.

    Four decimals, not one, because flyers round again to a whole percent. Going through
    one decimal would turn 50.47 into 50.5 and then 51.
    """
    return round_to(value, "0.0001")


def format_dollars(value: Decimal | int | str, cents: bool = False) -> str:
    """Format as $1,234 or, with cents, $1,234.50. Does not depend on locale."""
    amount = round_to(value, "0.01" if cents else 1)
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,.{2 if cents else 0}f}"
