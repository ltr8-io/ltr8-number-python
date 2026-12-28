"""
Exact arithmetic on a number's value, in integers alone. ``Decimal`` rounds what it computes to the
precision of the caller's context, so nothing here computes with one.

A value is ``(number, twos, fives)``, which is ``number`` times ``2**twos`` times ``5**fives``. It
holds a decimal, whose two exponents are the same, and a hexadecimal float, whose ``fives`` is 0.
"""

from __future__ import annotations

import math
import struct
import sys
from decimal import Decimal
from typing import NamedTuple, TypeAlias

Exact: TypeAlias = tuple[int, int, int]

# A process may lower the decimal digits that ``int`` reads and ``str`` writes, but not below this.
_ALWAYS = sys.int_info.str_digits_check_threshold
_PAST_ALWAYS: int = 10**_ALWAYS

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
    """
    The integer that decimal digits write, whatever ``sys.set_int_max_str_digits`` says. The zeros
    that begin a block are left off before ``int`` reads it, as in ``based_to_int``.
    """
    if len(digits) <= _ALWAYS:
        return int(digits.lstrip("0") or "0")
    return digits_to_int(digits[:-_ALWAYS]) * _PAST_ALWAYS + digits_to_int(digits[-_ALWAYS:])


def based_to_int(digits: str, radix: int) -> int:
    """
    The integer that digits of a radix of 2, 8 or 16 write, separators among them. The zeros and
    separators that begin them are left off: ``int`` of a long run of zero digits is a small number,
    and on Python 3.14 and 3.15 it was seen to keep the memory made for the digits, which a small
    integer that the interpreter reuses then holds for a program that keeps an ordinary ``int``.
    """
    return int(digits.lstrip("0_") or "0", radix)


def int_to_digits(number: int) -> str:
    """The decimal digits of an integer that is not negative, as ``digits_to_int`` reads them."""
    if number < _PAST_ALWAYS:
        return str(number)
    rest, last = divmod(number, _PAST_ALWAYS)
    return f"{int_to_digits(rest)}{last:0{_ALWAYS}}"


def make_decimal(negative: bool, digits: str, exponent: int) -> Decimal:
    """
    The decimal of those digits and that exponent, exactly. Where Python is built without the
    library that ``decimal`` is written for, ``decimal`` is in Python, and reads a text and an
    ``int`` by way of ``int`` and ``str``, with their limit.
    """
    if len(digits) <= _ALWAYS:
        return Decimal(f"{'-' if negative else ''}{digits}e{exponent}")
    return Decimal((int(negative), tuple(map(int, digits)), exponent))


def int_to_decimal(number: int) -> Decimal:
    return make_decimal(number < 0, int_to_digits(abs(number)), 0)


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


def canonical(value: Exact) -> Exact:
    """The same value, with no factor of ten in its number."""
    number, twos, fives = value
    if not number:
        return 0, 0, 0
    while not number % 10:
        number //= 10
        twos += 1
        fives += 1
    return number, twos, fives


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


def least_digits(number: int) -> int:
    """
    The fewest decimal digits an integer that is not negative of its bits may have, from its bits
    alone: its count, or one under it.
    """
    if number < _PAST_ALWAYS:
        return len(str(number))
    return (number.bit_length() - 1) * 30_102_999_566_398 // 10**14 + 1


def digit_count(number: int) -> int:
    """
    The decimal digits of an integer that is not negative, counted from its bits and a power of
    ten or two, and never by writing them out.
    """
    # 2**(bits - 1) <= number, and log10(2) is above this figure, so the count is at least this.
    count = least_digits(number)
    if number < _PAST_ALWAYS:
        return count
    while number >= 10**count:
        count += 1
    return count


class Binary(NamedTuple):
    """A format of IEEE 754, as ``nearest_float`` takes one."""

    bits: int
    least: int
    greatest: int


BINARY32 = Binary(24, -149, 128)
BINARY64 = Binary(53, -1074, 1024)
_FLOAT32 = struct.Struct("<f")
_BITS32 = struct.Struct("<I")


def exact_of_float(value: float) -> Exact:
    """The exact value of a finite float."""
    number, divisor = value.as_integer_ratio()
    return number, 1 - divisor.bit_length(), 0


def nearest(value: Exact, binary: Binary) -> float:
    """The float of the format nearest a value of either sign, ties to even, rounded once."""
    number, twos, fives = value
    magnitude = nearest_float((abs(number), twos, fives), *binary)
    return -magnitude if number < 0 else magnitude


def is_binary32(value: float) -> bool:
    """Whether a binary32 holds the float exactly: every NaN and infinity among them."""
    if math.isnan(value) or math.isinf(value):
        return True
    if abs(value) > _GREATEST32:
        return False
    held: float = _FLOAT32.unpack(_FLOAT32.pack(value))[0]
    return held == value


_GREATEST32 = math.ldexp(2**24 - 1, 104)


def next_up(value: float, binary: Binary) -> float:
    """The next float of the format above a finite one, or an infinity."""
    if binary is BINARY64:
        return math.nextafter(value, math.inf)
    if value == 0:
        return math.ldexp(1, -149)
    bits: int = _BITS32.unpack(_FLOAT32.pack(value))[0]
    bits = bits + 1 if value > 0 else bits - 1
    if bits & 0x7FFFFFFF >= 0x7F800000:
        return math.inf
    after: float = _FLOAT32.unpack(_BITS32.pack(bits))[0]
    return after


def next_down(value: float, binary: Binary) -> float:
    return -next_up(-value, binary)


def is_even(value: float, binary: Binary) -> bool:
    """Whether the last bit of the float's significand is 0."""
    mantissa, power = math.frexp(abs(value))
    unit = max(power - binary.bits, binary.least)
    return not int(math.ldexp(mantissa, power - unit)) & 1


def halfway(low: float, high: float) -> Exact:
    """The exact value halfway between two finite floats."""
    a, a_twos, _ = exact_of_float(low)
    b, b_twos, _ = exact_of_float(high)
    least = min(a_twos, b_twos)
    return (a << (a_twos - least)) + (b << (b_twos - least)), least - 1, 0
