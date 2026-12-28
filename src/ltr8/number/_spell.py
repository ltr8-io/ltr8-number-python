"""
The spelling of each value a format writes, laid out by hand: no ``Decimal`` writes itself, since
its ``str`` follows the caller's context. A text past any length a format admits is not built: its
spelling answers its length alone, which a refusal counts.
"""

import math
from decimal import Decimal
from typing import TypeAlias

from ._exact import BINARY32, digit_count, exact_of_float, int_to_digits, least_digits, nearest
from ._forms import LEAST_EXPONENT
from ._held import decimal_tuple

# A text, or the code points of one too long to build.
Spelt: TypeAlias = str | int

# A decimal's sign, its digits with no leading zero, ``0`` of a zero, and its exponent.
DecimalParts: TypeAlias = tuple[bool, str, int]


def spell_integer(value: int, longest: int, *, counted: bool = True) -> Spelt:
    """
    RFC 8259's ``int``: ``-`` before a negative integer, and its digits. Not ``counted``, as a
    check asks, a text that its bits alone put past ``longest`` answers the least count it may
    have, which is past it too, and no power of ten is built to count it exactly.
    """
    magnitude = -value if value < 0 else value
    if not counted:
        least = least_digits(magnitude) + (value < 0)
        if least > longest:
            return least
    count = digit_count(magnitude) + (value < 0)
    if count > longest:
        return count
    return f"{'-' if value < 0 else ''}{int_to_digits(magnitude)}"


def spell_rational(
    numerator: int, denominator: int, longest: int, *, counted: bool = True
) -> Spelt:
    """
    The numerator, with ``-`` before a negative one, ``/`` and the denominator, as given. Not
    ``counted``, a text past ``longest`` by its bits alone answers the least count it may have.
    """
    magnitude = -numerator if numerator < 0 else numerator
    if not counted:
        least = (numerator < 0) + least_digits(magnitude) + 1 + least_digits(denominator)
        if least > longest:
            return least
    count = (numerator < 0) + digit_count(magnitude) + 1 + digit_count(denominator)
    if count > longest:
        return count
    sign = "-" if numerator < 0 else ""
    return f"{sign}{int_to_digits(magnitude)}/{int_to_digits(denominator)}"


def decimal_parts(value: Decimal) -> DecimalParts | str:
    """
    The parts of a decimal as a read gives one back, or the text of a special value. A zero has no
    sign, no power of ten above 0, and none below decimal128's least. It is read by what the value
    holds, which looks at no context and raises nothing of a signalling NaN.
    """
    negative, digits, exponent = decimal_tuple(value)
    if not isinstance(exponent, int):
        if exponent == "F":
            return "-.inf" if negative else ".inf"
        return ".nan"
    text = "".join(map(str, digits)).lstrip("0")
    if not text:
        return False, "0", min(max(exponent, LEAST_EXPONENT), 0)
    return bool(negative), text, exponent


def spell_decimal(parts: DecimalParts, plain: bool, longest: int) -> Spelt:
    """
    The General Decimal Arithmetic's scientific string, with a lowercase ``e`` and a sign on every
    exponent; or, ``plain``, the digits and their point with no exponent at every power of ten.
    """
    count = decimal_length(parts, plain)
    return count if count > longest else decimal_text(parts, plain)


def _is_plain(parts: DecimalParts, plain: bool) -> bool:
    _, digits, exponent = parts
    return plain or (exponent <= 0 and exponent + len(digits) - 1 >= -6)


def decimal_length(parts: DecimalParts, plain: bool) -> int:
    negative, digits, exponent = parts
    size = len(digits)
    if _is_plain(parts, plain):
        if exponent >= 0:
            return negative + size + exponent
        whole = size + exponent
        return negative + (size + 1 if whole > 0 else 2 - whole + size)
    return negative + size + (size > 1) + 2 + len(str(abs(exponent + size - 1)))


def decimal_text(parts: DecimalParts, plain: bool) -> str:
    negative, digits, exponent = parts
    sign = "-" if negative else ""
    if _is_plain(parts, plain):
        if exponent >= 0:
            return sign + digits + "0" * exponent
        whole = len(digits) + exponent
        if whole > 0:
            return f"{sign}{digits[:whole]}.{digits[whole:]}"
        return f"{sign}0.{'0' * -whole}{digits}"
    adjusted = exponent + len(digits) - 1
    rest = f".{digits[1:]}" if len(digits) > 1 else ""
    return f"{sign}{digits[0]}{rest}e{'+' if adjusted >= 0 else '-'}{abs(adjusted)}"


def spell_complex(real: DecimalParts, imag: DecimalParts, plain: bool, longest: int) -> Spelt:
    """Both parts always: the real part, the sign of the imaginary part, its magnitude, ``i``."""
    magnitude = (False, imag[1], imag[2])
    count = decimal_length(real, plain) + 1 + decimal_length(magnitude, plain) + 1
    if count > longest:
        return count
    sign = "-" if imag[0] else "+"
    return f"{decimal_text(real, plain)}{sign}{decimal_text(magnitude, plain)}i"


def spell_special(value: float) -> str | None:
    """The text of a NaN or an infinity, or None of a finite float."""
    if math.isnan(value):
        return ".nan"
    if value == math.inf:
        return ".inf"
    if value == -math.inf:
        return "-.inf"
    return None


def spell_float(value: float, binary32: bool, plain: bool) -> str:
    """
    A finite float in ECMAScript's layout, its sign kept on a zero: the fewest digits that read
    back to the same float of the width, of several the nearest, and of two as near the even. A
    binary32's digits are its own. ``plain`` writes no exponent at any power of ten.
    """
    negative = math.copysign(1.0, value) < 0
    sign = "-" if negative else ""
    if value == 0:
        return f"{sign}0"
    digits, power = shortest32(abs(value)) if binary32 else shortest64(abs(value))
    return sign + layout(digits, power, plain)


def shortest64(value: float) -> tuple[str, int]:
    """
    The digits d1...dk and the power n of a positive binary64, such that 0.d1...dk times 10**n is
    its shortest text: what ``repr`` gives, of the float's own class.
    """
    mantissa, _, power = float.__repr__(value).partition("e")
    whole, _, fraction = mantissa.partition(".")
    written = whole + fraction
    digits = written.lstrip("0")
    point = len(whole) - (len(written) - len(digits)) + (int(power) if power else 0)
    return digits.rstrip("0"), point


def shortest32(value: float) -> tuple[str, int]:
    """
    The digits d1...dk and the power n of a positive binary32, such that 0.d1...dk times 10**n
    reads back to it, with k the fewest, and of two such of k digits the nearest, then the even.
    """
    number, twos, _ = exact_of_float(value)
    # 10**(power - 1) <= value < 10**power.
    power = math.floor(math.log10(value)) + 1
    if _at_least(number, twos, power):
        power += 1
    elif not _at_least(number, twos, power - 1):
        power -= 1
    for size in range(1, 10):
        scale = power - size
        numerator = number << max(twos, 0)
        denominator = 1 << max(-twos, 0)
        if scale >= 0:
            denominator *= 10**scale
        else:
            numerator *= 10**-scale
        low, rest = divmod(numerator, denominator)
        found: list[tuple[int, int]] = []
        for candidate, distance in ((low, rest), (low + 1, denominator - rest)):
            if nearest((candidate, scale, scale), BINARY32) == value:
                found.append((distance, candidate))
            if not rest:
                break
        if found:
            found.sort(key=lambda pair: (pair[0], pair[1] & 1))
            digits = str(found[0][1])
            return digits.rstrip("0"), scale + len(digits)
    raise AssertionError("every binary32 has a text of nine digits")


def _at_least(number: int, twos: int, power: int) -> bool:
    """Whether ``number * 2**twos`` is at least ``10**power``."""
    left = number << max(twos, 0)
    right = 1 << max(-twos, 0)
    if power >= 0:
        right *= 10**power
    else:
        left *= 10**-power
    return left >= right


def layout(digits: str, power: int, plain: bool) -> str:
    """ECMAScript's Number::toString of 0.d1...dk times 10**n, or with no exponent, ``plain``."""
    size = len(digits)
    if plain or -6 < power <= 21:
        if power >= size:
            return digits + "0" * (power - size)
        if power > 0:
            return f"{digits[:power]}.{digits[power:]}"
        return f"0.{'0' * -power}{digits}"
    rest = f".{digits[1:]}" if size > 1 else ""
    shown = power - 1
    return f"{digits[0]}{rest}e{'+' if shown >= 0 else '-'}{abs(shown)}"
