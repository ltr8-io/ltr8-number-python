"""A float written as a text that reads back to it."""

import math
import random
import struct
from typing import Any

import pytest

from ltr8.number import FloatFormat, format_float


def test_writes_a_finite_float_that_rfc_8259_reads() -> None:
    fmt = FloatFormat.STANDARD
    chosen = random.Random(5)
    values = [0.0, -0.0, 1.0, 0.1, 1e16, 1e-5, 5e-324, 1.7976931348623157e308, 2.0**53]
    while len(values) < 5_000:
        (value,) = struct.unpack("d", chosen.randbytes(8))
        if math.isfinite(value):
            values.append(value)
    for value in values:
        read = fmt.read(format_float(value))
        assert struct.pack("d", read) == struct.pack("d", value)


def test_writes_the_special_values() -> None:
    fmt = FloatFormat(allow_special_values=True)
    assert [format_float(value) for value in (math.nan, math.inf, -math.inf)] == [
        ".nan",
        ".inf",
        "-.inf",
    ]
    assert fmt.read(format_float(math.inf)) == math.inf
    assert fmt.read(format_float(-math.inf)) == -math.inf
    assert math.isnan(fmt.read(format_float(-math.nan)))
    # As the float format writes each.
    for value in (math.nan, -math.nan, math.inf, -math.inf):
        assert format_float(value) == fmt.write(value)


def test_writes_a_subclass_as_a_float() -> None:
    class Shown(float):
        def __repr__(self) -> str:
            return "Shown"

    assert format_float(Shown(1.5)) == "1.5"


@pytest.mark.parametrize("wrong", [1, True, "1.0", None])
def test_writes_a_float_alone(wrong: Any) -> None:
    with pytest.raises(TypeError, match="the value must be a float"):
        format_float(wrong)
