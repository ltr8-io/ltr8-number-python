"""The writer of an exact decimal as plain text, to a number of places."""

from decimal import Decimal
from typing import Any, Literal, TypeAlias, final, get_args

from ._errors import NumberConstraintError
from ._grammar import check_figure
from ._held import decimal_tuple
from ._kind import is_a

Rounding: TypeAlias = Literal["half_even", "half_away_from_zero"]
_ROUNDINGS: dict[str, Rounding] = {name: name for name in get_args(Rounding)}
_MOST = 1_024
# The longest text the writer writes, in code points: the TypeScript's, the longest a string of
# its host holds, so that every port refuses the same values.
LONGEST = 2**29 - 24


def _places(name: str, value: object, least: int, most: int) -> int:
    figure = check_figure(name, value)
    if not least <= figure <= most:
        raise ValueError(f"{name} must be from {least} to {most}")
    return figure


def _rounding(value: object) -> Rounding:
    if not is_a(value, str):
        raise TypeError(f"rounding must be a str, not {type(value).__name__}")
    # A plain ``str``, made before it is compared: a subclass's ``__eq__`` and ``__hash__`` are
    # its own, and are never called.
    plain = str.__str__(value)
    if plain not in _ROUNDINGS:
        raise ValueError("rounding is one of half_even, half_away_from_zero")
    return _ROUNDINGS[plain]


def _increment(digits: str) -> str:
    """The digits of the integer one above, written as text: no ``int`` is made of them."""
    nines = len(digits) - len(digits.rstrip("9"))
    head = digits[: len(digits) - nines]
    head = f"{head[:-1]}{chr(ord(head[-1]) + 1)}" if head else "1"
    return head + "0" * nines


@final
class DecimalWriter:
    """
    Writes an exact ``Decimal`` as plain text to a number of places: an optional ``-``, the
    integer digits with no leading zero, ``0`` for none, and then, where there is a fraction digit
    to write, a ``.`` and the fraction. It never writes an exponent. Trailing zeros are dropped
    down to ``min_fraction_digits``, so the number is written and not its scale, and a zero, and a
    value that rounds to one, has no sign. The text is a ``number`` of RFC 8259, which reads back
    to the number written, once rounded. It is immutable, and may be shared between threads.

    The answer turns on the value's digits and its exponent alone, whatever its scale: no power of
    ten of the scale is built, no digit of a value rounded to zero or refused is written out, and
    no context of the caller's changes it.

    Args:
        max_fraction_digits: The most places written, 0 to 1,024, the value rounded to them; or
            None, to round nothing.
        min_fraction_digits: The least places written, with zeros, 0 to ``max_fraction_digits``,
            or to 1,024 where that is None.
        rounding: The rule at a tie: ``"half_even"`` or ``"half_away_from_zero"``.
        max_integer_digits: The most digits before the point, once rounded, 1 to 1,024; or None.

    Raises:
        TypeError: if an option is of the wrong type, a ``bool`` figure among them.
        ValueError: if a figure is out of its range, or ``rounding`` is of another name.
    """

    __slots__ = ("_max_fraction", "_max_integer", "_min_fraction", "_rounding")

    _max_fraction: int | None
    _min_fraction: int
    _rounding: Rounding
    _max_integer: int | None

    def __init__(
        self,
        *,
        max_fraction_digits: int | None = None,
        min_fraction_digits: int = 0,
        rounding: Rounding = "half_even",
        max_integer_digits: int | None = None,
    ) -> None:
        most = None
        if max_fraction_digits is not None:
            most = _places("max_fraction_digits", max_fraction_digits, 0, _MOST)
        least = _places(
            "min_fraction_digits", min_fraction_digits, 0, _MOST if most is None else most
        )
        integer = None
        if max_integer_digits is not None:
            integer = _places("max_integer_digits", max_integer_digits, 1, _MOST)
        setting = object.__setattr__
        setting(self, "_max_fraction", most)
        setting(self, "_min_fraction", least)
        setting(self, "_rounding", _rounding(rounding))
        setting(self, "_max_integer", integer)

    @property
    def max_fraction_digits(self) -> int | None:
        return self._max_fraction

    @property
    def min_fraction_digits(self) -> int:
        return self._min_fraction

    @property
    def rounding(self) -> Rounding:
        return self._rounding

    @property
    def max_integer_digits(self) -> int | None:
        return self._max_integer

    def write(self, value: Decimal, /) -> str:
        """
        The plain text of the decimal, rounded to ``max_fraction_digits``.

        Raises:
            NumberConstraintError: ``'MAX_INTEGER_DIGITS'``, whose ``bound`` is the figure, where
                the value once rounded has more digits before its point.
            ValueError: where the value is a NaN or an infinity, which has no plain text, or its
                text would be longer than 536,870,888 code points, judged before any is built.
            TypeError: if the value is no ``Decimal``.
        """
        if not is_a(value, Decimal):
            raise TypeError(f"the value must be a Decimal, not {type(value).__name__}")
        # By what the value holds, which looks at no context and raises nothing.
        negative, figures, exponent = decimal_tuple(value)
        if not is_a(exponent, int):
            raise ValueError("the value is a NaN or an infinity, which has no plain text")
        digits = "".join(map(str, figures)).lstrip("0")
        most = self._max_fraction
        if most is not None and exponent < -most:
            digits = self._rounded(digits, -most - exponent)
            exponent = -most
        whole = max(len(digits) + exponent, 0) if digits else 0
        if self._max_integer is not None and whole > self._max_integer:
            raise NumberConstraintError(
                f"the value has more than {self._max_integer} digits before its point, once"
                " rounded",
                "MAX_INTEGER_DIGITS",
                self._max_integer,
            )
        # The places that hold a digit other than a trailing zero, and the places written.
        significant = 0
        if digits and exponent < 0:
            significant = -exponent - min(len(digits) - len(digits.rstrip("0")), -exponent)
        places = max(significant, self._min_fraction)
        length = (negative and bool(digits)) + max(whole, 1) + (1 + places if places else 0)
        if length > LONGEST:
            raise ValueError(
                f"the text would be {length} code points long, longer than the writer writes,"
                f" {LONGEST}"
            )
        sign = "-" if negative and digits else ""
        if not whole:
            integer = "0"
        elif exponent >= 0:
            integer = digits + "0" * exponent
        else:
            integer = digits[: len(digits) + exponent]
        if not places:
            return sign + integer
        fraction = ""
        if significant:
            fraction = digits[len(digits) + exponent :] if whole else digits
            fraction = ("0" * (-exponent - len(fraction)) + fraction)[:significant]
        return f"{sign}{integer}.{fraction}{'0' * (places - significant)}"

    def _rounded(self, digits: str, dropped: int) -> str:
        """The digits with ``dropped`` of them taken from the right, rounded by the rule."""
        size = len(digits)
        if dropped > size:
            # Every digit lies more than one place below the last kept.
            return ""
        kept, rest = digits[: size - dropped], digits[size - dropped :]
        first = rest[0]
        if first > "5" or (first == "5" and rest[1:].strip("0")):
            up = True
        elif first < "5":
            up = False
        elif self._rounding == "half_away_from_zero":
            up = True
        else:
            up = bool(kept) and kept[-1] in "13579"
        if up:
            kept = _increment(kept)
        return kept.lstrip("0")

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._max_fraction is not None:
            given["max_fraction_digits"] = self._max_fraction
        if self._min_fraction:
            given["min_fraction_digits"] = self._min_fraction
        if self._rounding != "half_even":
            given["rounding"] = self._rounding
        if self._max_integer is not None:
            given["max_integer_digits"] = self._max_integer
        return given

    def _key(self) -> tuple[object, ...]:
        return self._max_fraction, self._min_fraction, self._rounding, self._max_integer

    def __eq__(self, other: object) -> bool:
        if not is_a(other, DecimalWriter):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((DecimalWriter, *self._key()))

    def __repr__(self) -> str:
        options = ", ".join(f"{name}={value!r}" for name, value in self._given().items())
        return f"DecimalWriter({options})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a DecimalWriter does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a DecimalWriter does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return _remade, (self._given(),)


def _remade(given: dict[str, Any]) -> DecimalWriter:
    return DecimalWriter(**given)
