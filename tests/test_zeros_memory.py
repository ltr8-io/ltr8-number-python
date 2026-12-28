"""
A read of a long run of zero digits leaves no memory held by the integers a program keeps. On
Python 3.14 and 3.15 the ``int`` of such a run was seen to keep the memory made for its digits, and
those versions reuse a few freed small integers, so a program that kept an ordinary ``int`` after
each read kept a part of it. No test here reads a clock.
"""

import gc
import tracemalloc
from collections.abc import Callable
from typing import Any

import pytest

from ltr8.number import DecimalFormat, FloatFormat, IntegerFormat, NumberGrammar

GRAMMAR = NumberGrammar(
    allow_radix_prefixes=True, allow_separators=True, allow_leading_point=True, max_length=1_024
)
OPTIONS: dict[str, Any] = {
    "allow_radix_prefixes": True,
    "allow_separators": True,
    "allow_leading_point": True,
    "max_length": 1_024,
}
INTEGER = IntegerFormat(**OPTIONS)
DECIMAL = DecimalFormat(**OPTIONS)
FLOAT = FloatFormat(allow_special_values=True, **OPTIONS)
FLOAT32 = FloatFormat(width="binary32", **OPTIONS)
ZEROS = 1_000
# The memory of the list that keeps the integers, and a little more.
LIMIT = 24 * 1024


def _held(read: Callable[[], Any]) -> int:
    read()
    gc.collect()
    tracemalloc.start()
    try:
        kept = []
        for number in range(300):
            read()
            kept.append(number + 10**6)
        gc.collect()
        assert len(kept) == 300
        return tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()


ZERO = "0" * ZEROS
INTEGERS = [prefix + ZERO + tail for prefix in ("0x", "0o", "0b") for tail in ("", "1", "_0", "_1")]
HEX_FLOATS = [
    "0x" + ZERO + "p0",
    "0x" + ZERO + "1p0",
    "0x0." + ZERO + "p-3",
    "0x0." + ZERO + "1p+9",
    "0x" + "0_" * 8 + ZERO + "p0",
]
READS: dict[str, Callable[[str], Any]] = {
    "IntegerFormat.read": INTEGER.read,
    "IntegerFormat.read_int64": INTEGER.read_int64,
    "FloatFormat.read": FLOAT.read,
    "FloatFormat.read, binary32": FLOAT32.read,
    "DecimalFormat.read": DECIMAL.read,
    "the form, to a float": lambda text: GRAMMAR.parse(text).to_float(),
    "the form, to a decimal": lambda text: GRAMMAR.parse(text).to_decimal(),  # type: ignore[union-attr]
}


@pytest.mark.parametrize("text", INTEGERS, ids=lambda text: text[:2] + text[-3:])
@pytest.mark.parametrize("name", READS)
def test_a_read_of_zero_digits_holds_nothing_for_the_integers_a_program_keeps(
    name: str, text: str
) -> None:
    read = READS[name]
    read(text)
    assert _held(lambda: read(text)) < LIMIT, (name, text[:2], text[-3:])


@pytest.mark.parametrize("text", HEX_FLOATS, ids=lambda text: text[:4] + text[-5:])
@pytest.mark.parametrize("name", ["binary64", "binary32"])
def test_a_read_of_a_hexadecimal_float_of_zero_digits_holds_nothing_either(
    name: str, text: str
) -> None:
    read = (FLOAT if name == "binary64" else FLOAT32).read_hex_float
    read(text)
    assert _held(lambda: read(text)) < LIMIT, (name, text[:4], text[-5:])


DECIMALS = [
    "1" + "0" * 1_023,
    "1e" + "0" * 1_020 + "1",
    "1e-" + "0" * 1_019 + "1",
    "0." + "0" * 1_021 + "1",
    "0." + "0" * 1_022,
    "-5." + "0" * 1_000,
    "9" + "0" * 700 + "." + "0" * 300,
]
DECIMAL_READS: dict[str, Callable[[str], Any]] = {
    "FloatFormat.read": FLOAT.read,
    "DecimalFormat.read": DECIMAL.read,
    "the form, to a float": lambda text: GRAMMAR.parse(text).to_float(),
}
# ``to_decimal`` of the form of ``1`` and zeros, ``to_fraction`` and the bounds divide and subtract
# integers, and what they leave is no reading of digits: they are not held to this.


@pytest.mark.parametrize("text", DECIMALS, ids=lambda text: text[:3] + text[-3:])
@pytest.mark.parametrize("name", DECIMAL_READS)
def test_a_read_of_decimal_digits_that_are_zeros_holds_nothing_either(name: str, text: str) -> None:
    read = DECIMAL_READS[name]
    read(text)
    assert _held(lambda: read(text)) < LIMIT, (name, text[:3], text[-3:])


@pytest.mark.parametrize("text", ["1" + "0" * 1_023, "7" + "0" * 600, "-9" + "0" * 1_000])
def test_a_read_of_an_integer_of_decimal_digits_that_are_zeros_holds_nothing(text: str) -> None:
    assert _held(lambda: INTEGER.read(text)) < LIMIT


def test_a_scan_of_a_long_run_of_zeros_makes_no_integer() -> None:
    text = "0x" + "0" * (1 << 20)
    assert GRAMMAR.scan(text) == len(text)
    assert _held(lambda: GRAMMAR.scan(text)) < LIMIT
