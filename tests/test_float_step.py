"""A step with two bounds of a float format, held to the hub's rule written here in exact fractions.

A step with two bounds makes no format where no multiple of it has a float within the bounds
rounded to the width: the range runs from halfway below the least such float to halfway above the
greatest, each end held where a value at it rounds into them, ties to the even float. Beside the
greatest finite float of either sign the range ends at 2**1024 - 2**970 of a binary64 and
2**128 - 2**103 of a binary32, which is not held, since a value there rounds to the infinity.
"""

import math
import random
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from ltr8.number import FloatFormat, Width

# The bits of the significand, the power of the least value above zero, and the power of two that
# every finite value is below.
WIDTHS: dict[Width, tuple[int, int, int]] = {
    "binary64": (53, -1074, 1024),
    "binary32": (24, -149, 128),
}
# A build: the width, the lower bound and whether it is exclusive, the upper bound and whether it
# is exclusive, and the step.
Build = tuple[Width, Fraction, bool, Fraction, bool, Fraction]


def _power(value: Fraction) -> int:
    """The power of two at or below a value above zero."""
    power = value.numerator.bit_length() - value.denominator.bit_length()
    if Fraction(2) ** power > value:
        power -= 1
    return power


def _quantum(value: Fraction, width: Width) -> int:
    bits, least, _ = WIDTHS[width]
    return max(_power(value) - bits + 1, least)


def _round(value: Fraction, width: Width) -> Fraction | None:
    """The float nearest a value, ties to even, as a fraction; None of an infinity."""
    _, _, greatest = WIDTHS[width]
    if not value:
        return Fraction(0)
    quantum = Fraction(2) ** _quantum(abs(value), width)
    held = round(abs(value) / quantum) * quantum
    if held >= Fraction(2) ** greatest:
        return None
    return held if value > 0 else -held


def _up(value: Fraction, width: Width) -> Fraction | None:
    """The next float above a float, None past the greatest."""
    _, least, greatest = WIDTHS[width]
    if value < 0:
        down = _down(-value, width)
        return None if down is None else -down
    if not value:
        return Fraction(2) ** least
    after = value + Fraction(2) ** _quantum(value, width)
    return None if after >= Fraction(2) ** greatest else after


def _down(value: Fraction, width: Width) -> Fraction | None:
    """The next float below a float, None past the least."""
    bits, least, _ = WIDTHS[width]
    if value <= 0:
        up = _up(-value, width)
        return None if up is None else -up
    power = _power(value)
    if value == Fraction(2) ** power:
        power -= 1
    return value - Fraction(2) ** max(power - bits + 1, least)


def _even(value: Fraction, width: Width) -> bool:
    if not value:
        return True
    return (abs(value) / Fraction(2) ** _quantum(abs(value), width)).numerator % 2 == 0


def _overflow(width: Width) -> Fraction:
    bits, _, greatest = WIDTHS[width]
    return Fraction(2) ** greatest - Fraction(2) ** (greatest - bits - 1)


def hub_makes(build: Build) -> bool:
    """Whether the hub's rule makes a format of two bounds and a step."""
    width, lower, lower_exclusive, upper, upper_exclusive, step = build
    low = _round(lower, width)
    high = _round(upper, width)
    if low is None or high is None:
        return False
    least = _up(low, width) if lower_exclusive else low
    greatest = _down(high, width) if upper_exclusive else high
    if least is None or greatest is None or least > greatest:
        return False
    below = _down(least, width)
    above = _up(greatest, width)
    if below is None:
        start, start_held = -_overflow(width), False
    else:
        start, start_held = (below + least) / 2, _even(least, width)
    if above is None:
        end, end_held = _overflow(width), False
    else:
        end, end_held = (greatest + above) / 2, _even(greatest, width)
    first = math.ceil(start / step)
    if not start_held and first * step == start:
        first += 1
    last = math.floor(end / step)
    if not end_held and last * step == end:
        last -= 1
    return first <= last


def _decimal(value: Fraction) -> Decimal:
    """The exact ``Decimal`` of a fraction whose denominator is a power of two."""
    denominator = value.denominator
    twos = denominator.bit_length() - 1
    assert denominator == 1 << twos
    return Decimal(f"{value.numerator * 5**twos}E-{twos}")


def port_makes(build: Build) -> bool:
    width, lower, lower_exclusive, upper, upper_exclusive, step = build
    options: dict[str, Any] = {
        "exclusive_min" if lower_exclusive else "min": _decimal(lower),
        "exclusive_max" if upper_exclusive else "max": _decimal(upper),
        "multiple_of": _decimal(step),
    }
    try:
        FloatFormat(width=width, **options)
    except ValueError:
        return False
    return True


def _greatest(width: Width) -> Fraction:
    bits, _, greatest = WIDTHS[width]
    return Fraction(2) ** greatest - Fraction(2) ** (greatest - bits)


def _f(text: str) -> Fraction:
    return Fraction(Decimal(text))


@pytest.mark.parametrize(
    ("width", "lower", "upper", "step"),
    [
        ("binary32", "-3.4028234663852886e38", "-3.4028234663852886e38", "8e39"),
        ("binary32", "3.4028234663852886e38", "3.4028234663852886e38", "9e38"),
        ("binary32", "3.4028230607370965e38", "3.4028234663852886e38", "28e130"),
        ("binary64", "1.7976931348623157e308", "1.7976931348623157e308", "1e308"),
    ],
)
def test_a_step_with_no_multiple_beside_the_greatest_float_makes_no_format(
    width: Width, lower: str, upper: str, step: str
) -> None:
    with pytest.raises(ValueError, match="multiple_of"):
        FloatFormat(
            width=width,
            min=Decimal(lower),
            max=Decimal(upper),
            multiple_of=Decimal(step),
        )
    assert not hub_makes((width, _f(lower), False, _f(upper), False, _f(step)))


@pytest.mark.parametrize(
    ("width", "lower", "upper", "step"),
    [
        ("binary32", "-3.4028234663852886e38", "-3.4028234663852886e38", "3.4028234663852886e38"),
        ("binary32", "3.4028234663852886e38", "3.4028234663852886e38", "1.7014117331926443e38"),
        ("binary32", "3.4028230607370965e38", "3.4028234663852886e38", "1e10"),
        ("binary64", "1.7976931348623157e308", "1.7976931348623157e308", "1.7976931348623157e308"),
        ("binary64", "-1.7976931348623157e308", "1.7976931348623157e308", "1e308"),
    ],
)
def test_a_step_with_a_multiple_beside_the_greatest_float_makes_one(
    width: Width, lower: str, upper: str, step: str
) -> None:
    FloatFormat(width=width, min=Decimal(lower), max=Decimal(upper), multiple_of=Decimal(step))
    assert hub_makes((width, _f(lower), False, _f(upper), False, _f(step)))


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("negative", [False, True])
@pytest.mark.parametrize("exclusive", [False, True])
@pytest.mark.parametrize(("past", "makes"), [(-1, True), (0, False), (1, False)])
def test_a_step_at_the_point_that_rounds_to_the_infinity(
    width: Width, negative: bool, exclusive: bool, past: int, makes: bool
) -> None:
    """The bounds hold the greatest float of a sign alone, an exclusive one from beside it. A step
    a part under the point that rounds to the infinity has its multiple there; at it and over it,
    none."""
    greatest = _greatest(width)
    beside = _down(greatest, width)
    assert beside is not None
    unit = Fraction(1, 2**40)
    step = _overflow(width) + past * unit
    if negative:
        lower, lower_exclusive = -greatest, False
        upper, upper_exclusive = (-beside, True) if exclusive else (-greatest, False)
    else:
        lower, lower_exclusive = (beside, True) if exclusive else (greatest, False)
        upper, upper_exclusive = greatest, False
    build: Build = (width, lower, lower_exclusive, upper, upper_exclusive, step)
    assert hub_makes(build) is makes
    assert port_makes(build) is makes


def _points(width: Width) -> list[Fraction]:
    """The floats the run's bounds sit at and beside: the greatest, the least subnormal, 1 and 0,
    of either sign, with their neighbours, the points halfway to them, and a part either side of
    those."""
    bits, least, _ = WIDTHS[width]
    centres = [_greatest(width), Fraction(2) ** least, Fraction(1), Fraction(0)]
    points: set[Fraction] = set()
    for centre in centres:
        for sign in (1, -1):
            value = sign * centre
            near = [value]
            for move in (_up, _down):
                held = move(value, width)
                if held is not None:
                    near.append(held)
                    half = (value + held) / 2
                    tiny = Fraction(2) ** (_quantum(abs(half) or Fraction(2) ** least, width) - 8)
                    near += [half, half - tiny, half + tiny]
            points.update(near)
    points.add(_overflow(width) - Fraction(2) ** (WIDTHS[width][2] - bits - 8))
    points.add(-(_overflow(width) - Fraction(2) ** (WIDTHS[width][2] - bits - 8)))
    return sorted(points)


def _steps(width: Width, points: list[Fraction], rng: random.Random) -> Fraction:
    bits, least, greatest = WIDTHS[width]
    choice = rng.randrange(6)
    if choice == 0:
        return _overflow(width) * Fraction(rng.randrange(1, 9), rng.choice((1, 2, 4, 8)))
    if choice == 1:
        return _greatest(width) / rng.choice((1, 2, 4, 8)) + rng.choice((-1, 0, 1)) * Fraction(
            2
        ) ** (greatest - bits - rng.randrange(1, 4))
    if choice == 2:
        return Fraction(2) ** rng.randrange(least - 2, greatest + 2)
    if choice == 3:
        return rng.randrange(1, 64) * Fraction(2) ** rng.randrange(least - 4, greatest + 4)
    if choice == 4:
        candidates = [abs(p) for p in points if p]
        return rng.choice(candidates) * rng.randrange(1, 5)
    return Fraction(rng.randrange(1, 2**30)) * Fraction(2) ** rng.randrange(least, greatest - 30)


def test_fifty_thousand_builds_beside_the_greatest_least_one_and_zero() -> None:
    rng = random.Random(20261229)
    points = {width: _points(width) for width in WIDTHS}
    made = refused = 0
    wrong: list[Build] = []
    for _ in range(50_000):
        width = rng.choice(tuple(WIDTHS))
        lower, upper = sorted((rng.choice(points[width]), rng.choice(points[width])))
        build: Build = (
            width,
            lower,
            rng.random() < 0.3,
            upper,
            rng.random() < 0.3,
            _steps(width, points[width], rng),
        )
        expected = hub_makes(build)
        if port_makes(build) is not expected:
            wrong.append(build)
        made += expected
        refused += not expected
    print(f"50000 builds: {made} made, {refused} made none, {len(wrong)} disagree")
    assert not wrong, wrong[:5]
    assert made > 5_000
    assert refused > 5_000
