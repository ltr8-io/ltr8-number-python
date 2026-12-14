"""
Exact arithmetic on a number's value, in integers alone. ``Decimal`` rounds what it computes to the
precision of the caller's context, so nothing here computes with one.

A value is ``(number, twos, fives)``, which is ``number`` times ``2**twos`` times ``5**fives``. It
holds a decimal, whose two exponents are the same, and a hexadecimal float, whose ``fives`` is 0.
"""

from __future__ import annotations

import math
import sys
from decimal import Decimal
from typing import TypeAlias

Exact: TypeAlias = tuple[int, int, int]

# A process may lower the digits that ``int(text)`` reads, but not below this.
_ALWAYS_READ = sys.int_info.str_digits_check_threshold

# A text may write an exponent of a thousand digits. One past these ends is held as if it were at
# the end, which changes no answer: the value there is already beyond every bound in size, is
# divided by all of a step's digits or by none of its powers of ten, and is an infinity or a zero to
# every float.
# A number has at most 1,024 hexadecimal digits, so 4,096 bits or 1,234 decimal digits. A bound or a
# step has at most 1,024 digits, which no power past 2**3401 divides, and an exponent of -8,192 to
# 8,192.
_LEAST_TEN = -9_500
_GREATEST_TEN = 12_000
_LEAST_TWO = -32_000
_GREATEST_TWO = 35_000


def digits_to_int(digits: str) -> int:
    """The integer that decimal digits write, whatever ``sys.set_int_max_str_digits`` says."""
    if len(digits) <= _ALWAYS_READ:
        return int(digits)
    return int(Decimal(digits))


def of_decimal(unscaled: int, exponent: int) -> Exact:
    """``unscaled`` times ten to the power of ``exponent``."""
    exponent = min(max(exponent, _LEAST_TEN), _GREATEST_TEN)
    return unscaled, exponent, exponent


def of_binary(significand: int, exponent: int) -> Exact:
    """``significand`` times two to the power of ``exponent``."""
    return significand, min(max(exponent, _LEAST_TWO), _GREATEST_TWO), 0


def compare(value: Exact, other: Exact) -> int:
    """Below zero, zero or above it, as ``value`` is below, equal to or above ``other``."""
    left, twos, fives = value
    right, other_twos, other_fives = other
    if left and right and (left < 0) == (right < 0):
        twos -= other_twos
        fives -= other_fives
        if twos > 0:
            left <<= twos
        elif twos < 0:
            right <<= -twos
        if fives > 0:
            left *= 5**fives
        elif fives < 0:
            right *= 5**-fives
    return (left > right) - (left < right)


def is_multiple(value: Exact, step: Exact) -> bool:
    """Whether ``value`` is an integer multiple of ``step``, which is above zero."""
    number, twos, fives = value
    divisor, step_twos, step_fives = step
    twos -= step_twos
    fives -= step_fives
    if twos < 0:
        divisor <<= -twos
    if fives < 0:
        divisor *= 5**-fives
    if twos > 0:
        number *= pow(2, twos, divisor)
    if fives > 0:
        number *= pow(5, fives, divisor)
    return not number % divisor


def quotient(value: Exact, step: Exact) -> tuple[int, int]:
    """``value`` over ``step``, as a numerator and a denominator above zero."""
    number, twos, fives = value
    divisor, step_twos, step_fives = step
    twos -= step_twos
    fives -= step_fives
    number *= 2 ** max(twos, 0) * 5 ** max(fives, 0)
    divisor *= 2 ** max(-twos, 0) * 5 ** max(-fives, 0)
    return number, divisor


def nearest_float(value: Exact, bits: int, least: int, greatest: int) -> float:
    """
    The float nearest ``value``, which is not below zero, ties to even, in a format of IEEE 754
    whose significand has ``bits`` bits. Its least value above zero is ``2**least``, and its finite
    values are below ``2**greatest``. It is rounded once, from the exact value.
    """
    number, twos, fives = value
    if not number:
        return 0.0
    divisor = 1
    if fives > 0:
        number *= 5**fives
    elif fives < 0:
        divisor = 5**-fives
    # The value is at or above 2**(size - 1), and below 2**(size + 1).
    size = number.bit_length() - divisor.bit_length() + twos
    unit = max(size - bits, least)
    whole, rest, whole_divisor = _in_units(number, divisor, twos - unit)
    if whole.bit_length() > bits:
        unit += 1
        whole, rest, whole_divisor = _in_units(number, divisor, twos - unit)
    if rest * 2 > whole_divisor or (rest * 2 == whole_divisor and whole & 1):
        whole += 1
    if whole.bit_length() + unit > greatest:
        return math.inf
    return math.ldexp(whole, unit)


def _in_units(number: int, divisor: int, shift: int) -> tuple[int, int, int]:
    """``number * 2**shift`` over ``divisor``: the quotient, the remainder and its divisor."""
    if shift >= 0:
        number <<= shift
    else:
        divisor <<= -shift
    return *divmod(number, divisor), divisor
