"""The bounds and the step of a parser, which judge the exact value that a text writes."""

from decimal import Decimal
from typing import NamedTuple

from ._errors import Constraint, NumberConstraintError
from ._exact import Exact, canonical, compare, digits_to_int, is_multiple, quotient

_MOST_DIGITS = 1_024
_LARGEST_INT = 10**_MOST_DIGITS
_MOST_EXPONENT = 8_192


class _Bound(NamedTuple):
    constraint: Constraint
    exact: Exact
    exclusive: bool

    @property
    def option(self) -> str:
        return self.constraint.lower()


class Bounds:
    """A lower bound, an upper bound and a step, each of which may be absent."""

    __slots__ = ("_lower", "_step", "_upper")

    def __init__(
        self,
        minimum: int | Decimal | None,
        exclusive_minimum: int | Decimal | None,
        maximum: int | Decimal | None,
        exclusive_maximum: int | Decimal | None,
        multiple_of: int | Decimal | None,
    ) -> None:
        self._lower = _one_of(
            _bound("MIN", minimum), _bound("EXCLUSIVE_MIN", exclusive_minimum, exclusive=True)
        )
        self._upper = _one_of(
            _bound("MAX", maximum), _bound("EXCLUSIVE_MAX", exclusive_maximum, exclusive=True)
        )
        self._step = _bound("MULTIPLE_OF", multiple_of)
        if self._step is not None and self._step.exact[0] <= 0:
            raise ValueError("multiple_of must be above 0")
        if self._lower is not None and self._upper is not None:
            self._check_range(self._lower, self._upper)

    def _check_range(self, lower: _Bound, upper: _Bound) -> None:
        order = compare(lower.exact, upper.exact)
        if order > 0 or (order == 0 and (lower.exclusive or upper.exclusive)):
            raise ValueError(f"no value meets both {lower.option} and {upper.option}")
        if self._step is None:
            return
        number, divisor = quotient(lower.exact, self._step.exact)
        least = number // divisor + 1 if lower.exclusive else -(-number // divisor)
        number, divisor = quotient(upper.exact, self._step.exact)
        greatest = -(-number // divisor) - 1 if upper.exclusive else number // divisor
        if least > greatest:
            raise ValueError(
                f"no multiple of multiple_of meets both {lower.option} and {upper.option}"
            )

    def settings(self) -> tuple[object, ...]:
        """What makes two alike: their options, each by its value."""
        return tuple(
            None if bound is None else (bound.constraint, canonical(bound.exact))
            for bound in (self._lower, self._upper, self._step)
        )

    def check(self, value: Exact) -> None:
        """Raises the refusal of the first of the bounds and the step that ``value`` breaks."""
        if self._lower is not None:
            order = compare(value, self._lower.exact)
            if order < 0 or (order == 0 and self._lower.exclusive):
                raise _refusal(self._lower)
        if self._upper is not None:
            order = compare(value, self._upper.exact)
            if order > 0 or (order == 0 and self._upper.exclusive):
                raise _refusal(self._upper)
        if self._step is not None and not is_multiple(value, self._step.exact):
            raise _refusal(self._step)

    def check_special(self, sign: str | None, nan: bool) -> None:
        """
        As ``check``, of a special value. A NaN breaks every bound, and an infinity the one on its
        side. Neither is a multiple of anything.
        """
        if self._lower is not None and (nan or sign == "-"):
            raise _refusal(self._lower)
        if self._upper is not None and (nan or sign != "-"):
            raise _refusal(self._upper)
        if self._step is not None:
            raise _refusal(self._step)


_BROKEN: dict[Constraint, str] = {
    "MIN": "the value is below the parser's min",
    "EXCLUSIVE_MIN": "the value is not above the parser's exclusive_min",
    "MAX": "the value is above the parser's max",
    "EXCLUSIVE_MAX": "the value is not below the parser's exclusive_max",
    "MULTIPLE_OF": "the value is not a multiple of the parser's multiple_of",
}


def _refusal(bound: _Bound) -> NumberConstraintError:
    return NumberConstraintError(_BROKEN[bound.constraint], bound.constraint)


def _one_of(inclusive: _Bound | None, exclusive: _Bound | None) -> _Bound | None:
    if inclusive is not None and exclusive is not None:
        raise ValueError(f"{inclusive.option} and {exclusive.option} are both set")
    return exclusive if inclusive is None else inclusive


def _bound(constraint: Constraint, value: object, *, exclusive: bool = False) -> _Bound | None:
    if value is None:
        return None
    name = constraint.lower()
    if isinstance(value, Decimal):
        sign, digits, exponent = value.as_tuple()
        if not isinstance(exponent, int):
            raise ValueError(f"{name} must be finite")
        if len(digits) > _MOST_DIGITS or abs(exponent) > _MOST_EXPONENT:
            raise ValueError(
                f"{name} must have at most {_MOST_DIGITS} digits,"
                f" and an exponent of -{_MOST_EXPONENT} to {_MOST_EXPONENT}"
            )
        unscaled = digits_to_int("".join(map(str, digits)))
        return _Bound(constraint, (-unscaled if sign else unscaled, exponent, exponent), exclusive)
    if isinstance(value, int) and not isinstance(value, bool):
        if not -_LARGEST_INT < value < _LARGEST_INT:
            raise ValueError(f"{name} must have at most {_MOST_DIGITS} digits")
        return _Bound(constraint, (int(value), 0, 0), exclusive)
    # A float is refused since it is seldom the number it was written as: 0.3 is not three tenths.
    raise TypeError(f"{name} must be an int or a Decimal, not {type(value).__name__}")
