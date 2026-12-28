"""The values of a ``number`` that the grammar matched: its integer, its decimal, its float."""

import math
from decimal import Decimal
from re import Match

from ._exact import (
    BINARY64,
    Binary,
    Exact,
    based_to_int,
    digits_to_int,
    int_to_decimal,
    nearest_float,
    of_binary,
    of_decimal,
)
from ._fault import Fault, syntax_fault
from ._forms import decimal_of, exponent_of, signed, unseparated


def is_special(found: Match[str]) -> bool:
    return found["infinity"] is not None or found["nan"] is not None


def based(found: Match[str]) -> int:
    """The magnitude of an integer with a radix prefix."""
    hexadecimal, octal, binary = found.group("hexadecimal", "octal", "binary")
    if hexadecimal is not None:
        return based_to_int(hexadecimal, 16)
    if octal is not None:
        return based_to_int(octal, 8)
    return based_to_int(binary, 2)


def is_decimal(found: Match[str]) -> bool:
    """Whether the number is in decimal digits, with or without a point or an exponent."""
    return found["integer"] is not None or found["fraction"] is not None


def magnitude(found: Match[str]) -> Exact:
    """The exact value of a finite ``number``, without its sign."""
    if not is_decimal(found):
        return based(found), 0, 0
    fraction = unseparated(found["fraction"] or "")
    return of_decimal(
        digits_to_int(unseparated(found["integer"] or "") + fraction),
        exponent_of(found["exponent_sign"], found["exponent"]) - len(fraction),
    )


def exact(found: Match[str]) -> Exact:
    """The exact value of a finite ``number``, with its sign."""
    number, twos, fives = magnitude(found)
    return signed(found["sign"], number), twos, fives


def decimal(found: Match[str]) -> Decimal | Fault:
    """The ``Decimal`` of a finite ``number``, or the fault of its exponent."""
    sign = found["sign"]
    if is_decimal(found):
        return decimal_of(
            sign,
            found["integer"],
            found["fraction"],
            exponent_of(found["exponent_sign"], found["exponent"]),
        )
    return int_to_decimal(signed(sign, based(found)))


def special_float(found: Match[str]) -> float:
    if found["nan"] is not None:
        return math.nan
    return -math.inf if found["sign"] == "-" else math.inf


def nearest_of(found: Match[str], binary: Binary) -> float:
    """The float of the width nearest a finite ``number``, rounded once, its sign kept on a 0."""
    if binary is BINARY64 and is_decimal(found):
        # The host reads a decimal text to the nearest binary64, ties to even, separators and
        # leading zeros among it: the grammar has judged its form.
        return float(found.group())
    value = nearest_float(magnitude(found), *binary)
    return -value if found["sign"] == "-" else value


def hex_exact(found: Match[str]) -> Exact:
    """The exact value of a ``hex-float``, with its sign."""
    _, integer, fraction, exponent_sign, exponent = found.groups()
    fraction = unseparated(fraction or "")
    significand = based_to_int(unseparated(integer or "") + fraction, 16)
    power = exponent_of(exponent_sign, exponent) - 4 * len(fraction)
    number, twos, fives = of_binary(significand, power)
    return signed(found["sign"], number), twos, fives


def hex_nearest(found: Match[str], binary: Binary) -> float:
    number, twos, fives = hex_exact(found)
    value = nearest_float((abs(number), twos, fives), *binary)
    return -value if found["sign"] == "-" else value


def decimal_point(found: Match[str]) -> Fault:
    """The refusal of a decimal where an integer is read: at its point, or its exponent's letter."""
    if found["fraction"] is None:
        return syntax_fault("DECIMAL", found.end("integer"))
    return syntax_fault("DECIMAL", found.start("fraction") - 1)


def integral(found: Match[str]) -> tuple[bool, str, int] | None:
    """
    The integer a decimal is, as its sign, its digits with no leading zero and the zeros after
    them, judged before the zeros are written out; or None where its value is no integer.
    """
    integer, fraction = found.group("integer", "fraction")
    power = exponent_of(found["exponent_sign"], found["exponent"])
    digits = unseparated(f"{integer or ''}{fraction or ''}").lstrip("0")
    zeros = power - len(unseparated(fraction or ""))
    if digits and zeros < 0:
        kept = len(digits) + zeros
        if kept <= 0 or digits[kept:].strip("0"):
            return None
        return found["sign"] == "-", digits[:kept], 0
    return found["sign"] == "-", digits, zeros if digits else 0
