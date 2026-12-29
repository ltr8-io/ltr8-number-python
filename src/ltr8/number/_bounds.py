"""
The bounds, the step and the size of a format: what they hold, whether they admit a value at all,
and the judgement of a value by them.
"""

import math
from decimal import Decimal
from typing import Any, NamedTuple, final

from ._errors import Constraint
from ._exact import (
    Binary,
    Exact,
    canonical,
    compare,
    digit_count,
    digits_to_int,
    exact_of_float,
    halfway,
    int_to_digits,
    is_even,
    is_multiple,
    make_decimal,
    nearest,
    next_down,
    next_up,
    quotient,
)
from ._fault import Fault
from ._grammar import check_figure, check_switch
from ._held import decimal_tuple
from ._kind import is_a

_MOST_DIGITS = 1_024
_LARGEST_INT = 10**_MOST_DIGITS
_MOST_EXPONENT = 8_192
MOST_BITS = 3_401


@final
class IntegerSize:
    """
    The size of an integer, in bits and signedness: with ``bits`` of N, a signed size holds two's
    complement's range, -2**(N-1) to 2**(N-1) - 1, and an unsigned one the raw bits', 0 to
    2**N - 1. It judges the value read, and nothing in the text is a bit pattern: ``-1`` is outside
    every unsigned size. It is immutable, and two of the same bits and signedness are equal.

    Args:
        bits: From 1 to 3,401, the most whose ends a bound may hold.
        signed: Whether the size is signed.

    Raises:
        TypeError: if ``bits`` is no ``int``, a ``bool`` among them, or ``signed`` no ``bool``.
        ValueError: if ``bits`` is not from 1 to 3,401.
    """

    __slots__ = ("_bits", "_signed")

    _bits: int
    _signed: bool

    def __init__(self, *, bits: int, signed: bool) -> None:
        figure = check_figure("bits", bits)
        if not 1 <= figure <= MOST_BITS:
            raise ValueError(f"bits must be from 1 to {MOST_BITS}")
        object.__setattr__(self, "_bits", figure)
        object.__setattr__(self, "_signed", check_switch("signed", signed))

    @property
    def bits(self) -> int:
        return self._bits

    @property
    def signed(self) -> bool:
        return self._signed

    @property
    def least(self) -> int:
        """The least integer the size holds."""
        return -(1 << (self._bits - 1)) if self._signed else 0

    @property
    def greatest(self) -> int:
        """The greatest integer the size holds."""
        return (1 << (self._bits - 1)) - 1 if self._signed else (1 << self._bits) - 1

    def __eq__(self, other: object) -> bool:
        if not is_a(other, IntegerSize):
            return NotImplemented
        return (self._bits, self._signed) == (other._bits, other._signed)

    def __hash__(self) -> int:
        return hash((IntegerSize, self._bits, self._signed))

    def __repr__(self) -> str:
        return f"IntegerSize(bits={self._bits}, signed={self._signed})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an IntegerSize does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an IntegerSize does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return _size, (self._bits, self._signed)


def _size(bits: int, signed: bool) -> IntegerSize:
    return IntegerSize(bits=bits, signed=signed)


def held_size(value: object) -> IntegerSize | None:
    if value is None or is_a(value, IntegerSize):
        return value
    raise TypeError(f"size must be an IntegerSize, not {type(value).__name__}")


class Bound(NamedTuple):
    constraint: Constraint
    exact: Exact
    exclusive: bool
    # The option as it was given, a plain ``int`` or a plain ``Decimal``.
    given: int | Decimal

    @property
    def option(self) -> str:
        return self.constraint.lower()


def _bound(constraint: Constraint, value: object, *, exclusive: bool = False) -> Bound | None:
    if value is None:
        return None
    name = constraint.lower()
    if is_a(value, Decimal):
        # By what the value holds, which no subclass's method replaces.
        sign, digits, exponent = decimal_tuple(value)
        if not is_a(exponent, int):
            raise ValueError(f"{name} must be finite")
        if len(digits) > _MOST_DIGITS or abs(exponent) > _MOST_EXPONENT:
            raise ValueError(
                f"{name} must have at most {_MOST_DIGITS} digits,"
                f" and an exponent of -{_MOST_EXPONENT} to {_MOST_EXPONENT}"
            )
        text = "".join(map(str, digits))
        unscaled = digits_to_int(text)
        return Bound(
            constraint,
            (-unscaled if sign else unscaled, exponent, exponent),
            exclusive,
            make_decimal(bool(sign), text, exponent),
        )
    if is_a(value, int) and not is_a(value, bool):
        plain = int.__index__(value)
        if not -_LARGEST_INT < plain < _LARGEST_INT:
            raise ValueError(f"{name} must have at most {_MOST_DIGITS} digits")
        return Bound(constraint, (plain, 0, 0), exclusive, plain)
    # A float is refused since it is seldom the number it was written as: 0.3 is not three tenths.
    raise TypeError(f"{name} must be an int or a Decimal, not {type(value).__name__}")


def _shown(value: int | Decimal) -> str:
    # A process may have ``str`` refuse an int of many digits.
    if is_a(value, int):
        return f"{'-' if value < 0 else ''}{int_to_digits(abs(value))}"
    return repr(value)


class _Side(NamedTuple):
    exact: Exact
    exclusive: bool
    option: str
    rounded: float | None


@final
class Bounds:
    """
    A lower bound, an upper bound and a step, each of which may be absent, held to a format: of a
    float, the bounds rounded once to its width, and judged so.
    """

    __slots__ = ("_float_lower", "_float_upper", "binary", "lower", "step", "upper")

    lower: Bound | None
    upper: Bound | None
    step: Bound | None
    binary: Binary | None
    _float_lower: float | None
    _float_upper: float | None

    def __init__(
        self,
        options: dict[str, object],
        size: IntegerSize | None,
        binary: Binary | None,
    ) -> None:
        lower = _bound("MIN", options["min"])
        exclusive_lower = _bound("EXCLUSIVE_MIN", options["exclusive_min"], exclusive=True)
        upper = _bound("MAX", options["max"])
        exclusive_upper = _bound("EXCLUSIVE_MAX", options["exclusive_max"], exclusive=True)
        step = _bound("MULTIPLE_OF", options["multiple_of"])
        if lower is not None and exclusive_lower is not None:
            raise ValueError("min and exclusive_min are both set, and a lower bound is one or none")
        if upper is not None and exclusive_upper is not None:
            raise ValueError(
                "max and exclusive_max are both set, and an upper bound is one or none"
            )
        if step is not None and step.exact[0] <= 0:
            raise ValueError("multiple_of must be above 0")
        self.lower = exclusive_lower if lower is None else lower
        self.upper = exclusive_upper if upper is None else upper
        self.step = step
        self.binary = binary
        self._float_lower = self._float_upper = None
        if binary is not None:
            for bound in (self.lower, self.upper):
                if bound is not None and math.isinf(nearest(bound.exact, binary)):
                    raise ValueError(
                        f"{bound.option} rounds to an infinity of the width, and a bound is finite"
                    )
            if self.lower is not None:
                self._float_lower = nearest(self.lower.exact, binary)
            if self.upper is not None:
                self._float_upper = nearest(self.upper.exact, binary)
        if size is not None:
            for bound in (self.lower, self.upper):
                if bound is not None and (
                    compare(bound.exact, (size.least, 0, 0)) < 0
                    or compare(bound.exact, (size.greatest, 0, 0)) > 0
                ):
                    raise ValueError(f"{bound.option} is outside the size of {size.bits} bits")
        self._check_range(size)

    def _side(self, bound: Bound | None, rounded: float | None, end: int | None) -> _Side | None:
        if bound is not None:
            if rounded is None:
                return _Side(bound.exact, bound.exclusive, bound.option, None)
            return _Side(exact_of_float(rounded), bound.exclusive, bound.option, rounded)
        if end is None:
            return None
        if self.binary is None:
            return _Side((end, 0, 0), False, "size", None)
        float_end = nearest((end, 0, 0), self.binary)
        if math.isinf(float_end):
            return None
        return _Side(exact_of_float(float_end), False, "size", float_end)

    def _check_range(self, size: IntegerSize | None) -> None:
        lower = self._side(self.lower, self._float_lower, None if size is None else size.least)
        upper = self._side(self.upper, self._float_upper, None if size is None else size.greatest)
        if lower is None or upper is None:
            return
        between = f"{lower.option} and {upper.option}"
        if lower.rounded is not None and upper.rounded is not None:
            order = (lower.rounded > upper.rounded) - (lower.rounded < upper.rounded)
        else:
            order = compare(lower.exact, upper.exact)
        if order > 0:
            raise ValueError(f"{between} leave no value between them: the lower is above")
        if order == 0 and (lower.exclusive or upper.exclusive):
            raise ValueError(f"{between} leave no value between them, an exclusive bound being one")
        if self.binary is not None and lower.rounded is not None and upper.rounded is not None:
            least = next_up(lower.rounded, self.binary) if lower.exclusive else lower.rounded
            greatest = next_down(upper.rounded, self.binary) if upper.exclusive else upper.rounded
            if least > greatest:
                raise ValueError(f"{between} leave no float of the width between them")
            if self.step is not None and not _float_holds_multiple(
                least, greatest, self.binary, self.step.exact
            ):
                raise ValueError(
                    f"{between} leave no float that a multiple of multiple_of rounds to"
                )
            return
        if self.step is not None and not holds_multiple(
            lower.exact, lower.exclusive, upper.exact, upper.exclusive, self.step.exact
        ):
            raise ValueError(f"{between} leave no multiple of multiple_of between them")

    @property
    def float_lower(self) -> float | None:
        return self._float_lower

    @property
    def float_upper(self) -> float | None:
        return self._float_upper

    def judge(self, value: Exact) -> Fault | None:
        """The first of the bounds and the step that an exact value breaks, the lower first."""
        lower, upper, step = self.lower, self.upper, self.step
        if lower is not None:
            order = compare(value, lower.exact)
            if order < 0 or (order == 0 and lower.exclusive):
                return Fault("BOUND", lower.constraint, None, None, lower.given)
        if upper is not None:
            order = compare(value, upper.exact)
            if order > 0 or (order == 0 and upper.exclusive):
                return Fault("BOUND", upper.constraint, None, None, upper.given)
        if step is not None and not is_multiple(value, step.exact):
            return Fault("BOUND", step.constraint, None, None, step.given)
        return None

    def judge_float(self, value: float, exact: Exact | None) -> Fault | None:
        """
        The first of the bounds and the step that a float breaks: the bounds rounded to the
        width judge the float, and the step the text's exact value, which a special value has none
        of, and so is no multiple.
        """
        lower, upper = self._float_lower, self._float_upper
        if (
            lower is not None
            and self.lower is not None
            and (value < lower or (value == lower and self.lower.exclusive))
        ):
            return Fault("BOUND", self.lower.constraint, None, None, lower)
        if (
            upper is not None
            and self.upper is not None
            and (value > upper or (value == upper and self.upper.exclusive))
        ):
            return Fault("BOUND", self.upper.constraint, None, None, upper)
        if self.step is not None and (exact is None or not is_multiple(exact, self.step.exact)):
            return Fault("CONSTRAINT", "MULTIPLE_OF")
        return None

    def given(self) -> dict[str, int | Decimal]:
        given: dict[str, int | Decimal] = {}
        for bound in (self.lower, self.upper, self.step):
            if bound is not None:
                given[bound.option] = bound.given
        return given

    def settings(self) -> tuple[object, ...]:
        """What makes two alike: their options, each by its value."""
        return tuple(
            None if bound is None else (bound.constraint, canonical(bound.exact))
            for bound in (self.lower, self.upper, self.step)
        )


def bound_options(
    minimum: object, exclusive_min: object, maximum: object, exclusive_max: object, step: object
) -> dict[str, object]:
    return {
        "min": minimum,
        "exclusive_min": exclusive_min,
        "max": maximum,
        "exclusive_max": exclusive_max,
        "multiple_of": step,
    }


def shown_bound(value: int | Decimal) -> str:
    return _shown(value)


def holds_multiple(
    low: Exact, low_exclusive: bool, high: Exact, high_exclusive: bool, step: Exact
) -> bool:
    """Whether a multiple of the step lies from ``low`` to ``high``, each end held or not."""
    number, divisor = quotient(low, step)
    least = number // divisor + 1 if low_exclusive else -(-number // divisor)
    number, divisor = quotient(high, step)
    greatest = -(-number // divisor) - 1 if high_exclusive else number // divisor
    return least <= greatest


def _float_holds_multiple(least: float, greatest: float, binary: Binary, step: Exact) -> bool:
    """
    Whether a multiple of the step has a float of the width from ``least`` to ``greatest``:
    whether one lies among the exact values that round into them, from halfway below the least to
    halfway above the greatest, each end held where a value at it rounds into them, ties going to
    the even float. Beside the greatest finite float of either sign the range ends at the point
    halfway to the next power of two, which is not held, since a value there rounds to the
    infinity: 2**1024 - 2**970 of a binary64, and 2**128 - 2**103 of a binary32.
    """
    below = next_down(least, binary)
    above = next_up(greatest, binary)
    if math.isinf(below):
        number, twos, fives = _overflow(binary)
        low, low_exclusive = (-number, twos, fives), True
    else:
        low, low_exclusive = halfway(below, least), not is_even(least, binary)
    if math.isinf(above):
        high, high_exclusive = _overflow(binary), True
    else:
        high, high_exclusive = halfway(greatest, above), not is_even(greatest, binary)
    return holds_multiple(low, low_exclusive, high, high_exclusive, step)


def _overflow(binary: Binary) -> Exact:
    """The least value that rounds to the infinity: halfway from the greatest finite float to
    ``2**greatest``, which is ``2**greatest - 2**(greatest - bits - 1)``."""
    return 2 ** (binary.bits + 1) - 1, binary.greatest - binary.bits - 1, 0


def size_digits(size: IntegerSize) -> int:
    """The most digits of an integer the size holds, which its ends have."""
    return max(digit_count(-size.least), digit_count(size.greatest))
