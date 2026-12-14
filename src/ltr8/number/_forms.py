"""The forms of a text, each part as written, and the values that a form is."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Literal, TypeAlias, TypeVar

from ._errors import NumberConstraintError
from ._exact import digits_to_int

Sign: TypeAlias = Literal["+", "-"]
Radix: TypeAlias = Literal[16, 8, 2]


class _Form:
    """
    What the forms share. A grammar alone makes one, so that its parts are always those of a text
    that was read, and no longer than the grammar admits.
    """

    __slots__: tuple[str, ...] = ()

    def __init__(self) -> None:
        raise TypeError(f"cannot create {type(self).__name__!r} instances: a NumberGrammar does")


_F = TypeVar("_F", bound=_Form)


def form_of(form_type: type[_F], *parts: object) -> _F:
    """A form of the type, from its parts in the order of its fields."""
    form = object.__new__(form_type)
    for name, part in zip(form_type.__slots__, parts, strict=True):
        object.__setattr__(form, name, part)  # a form is frozen
    return form


def unseparated(digits: str) -> str:
    return digits.replace("_", "") if "_" in digits else digits


def signed(sign: str | None, magnitude: int) -> int:
    return -magnitude if sign == "-" else magnitude


def exponent_of(sign: str | None, digits: str | None) -> int:
    return 0 if digits is None else signed(sign, digits_to_int(unseparated(digits)))


def digits_refusal(max_length: int) -> NumberConstraintError:
    return NumberConstraintError(
        f"the value has more than {max_length} digits when it is written out with no exponent",
        "max_length",
    )


def exact_decimal(
    text: str, integer: str | None, fraction: str | None, exponent: int, max_length: int
) -> Decimal:
    """
    The decimal that ``text``, with no separator, writes: its digits and its places as written. One
    of more than ``max_length`` digits written out is refused before it is built.
    """
    # Without an exponent, a value written out is never longer than its text.
    if exponent:
        digits = unseparated(f"{integer or ''}{fraction or ''}").lstrip("0")
        places = len(unseparated(fraction or "")) - exponent
        if not digits:
            # A zero has no power of ten above 0.
            places = max(places, 0)
        count = max(len(digits), places + 1) if places > 0 else len(digits) - places
        if count > max_length:
            raise digits_refusal(max_length)
        if not digits:
            return Decimal((0, (0,), -places))
    value = Decimal(text)
    # Nor has a zero a sign. This takes no context, as unary plus and ``abs`` do.
    return value if value else value.copy_abs()


@dataclass(frozen=True, slots=True, init=False, match_args=False)
class IntegerForm(_Form):
    """
    An integer in decimal digits, such as ``-12``.

    Attributes:
        sign: The sign, where one is written.
        digits: The digits, with their separators.
    """

    sign: Sign | None
    digits: str

    @property
    def value(self) -> int:
        """The integer."""
        return signed(self.sign, digits_to_int(unseparated(self.digits)))

    def to_decimal(self) -> Decimal:
        """The integer, as a ``Decimal``."""
        return Decimal(self.value)

    def to_float(self) -> float:
        """The ``float`` nearest the integer: an infinity past the greatest, and ``-0.0`` of -0."""
        return float((self.sign or "") + self.digits)


@dataclass(frozen=True, slots=True, init=False, match_args=False)
class BasedIntegerForm(_Form):
    """
    An integer with a radix prefix, such as ``0xff``.

    Attributes:
        sign: The sign, where one is written.
        radix: 16, 8 or 2, for ``0x``, ``0o`` and ``0b``.
        digits: The digits after the prefix, with their separators.
    """

    sign: Sign | None
    radix: Radix
    digits: str

    @property
    def value(self) -> int:
        """The integer."""
        return signed(self.sign, int(self.digits, self.radix))

    def to_decimal(self) -> Decimal:
        """The integer, as a ``Decimal``."""
        return Decimal(self.value)

    def to_float(self) -> float:
        """The ``float`` nearest the integer: an infinity past the greatest, and ``-0.0`` of -0."""
        return based_float(self.sign, int(self.digits, self.radix))


def based_float(sign: str | None, magnitude: int) -> float:
    try:
        nearest = float(magnitude)
    except OverflowError:
        nearest = math.inf
    return -nearest if sign == "-" else nearest


@dataclass(frozen=True, slots=True, init=False, match_args=False)
class FloatForm(_Form):
    """
    A decimal with a point or an exponent, such as ``-1.50e3``. It holds the number whole, whatever
    its exponent: the value is ``unscaled`` times ten to the power of ``-scale``.

    Attributes:
        sign: The sign, where one is written.
        integer: The digits before the point, with their separators. None where the text begins
            with its point.
        fraction: The digits after the point, where there is one.
        exponent_sign: The exponent's sign, where one is written.
        exponent: The exponent's digits, where there is an exponent.
    """

    sign: Sign | None
    integer: str | None
    fraction: str | None
    exponent_sign: Sign | None
    exponent: str | None
    _max_length: int = field(repr=False, compare=False)

    @property
    def unscaled(self) -> int:
        """The digits before and after the point as one integer, with the sign."""
        digits = unseparated(f"{self.integer or ''}{self.fraction or ''}")
        return signed(self.sign, digits_to_int(digits))

    @property
    def scale(self) -> int:
        """The number of digits after the point, less the exponent."""
        places = len(unseparated(self.fraction or ""))
        return places - exponent_of(self.exponent_sign, self.exponent)

    def to_decimal(self) -> Decimal:
        """
        The exact value, with its places as written: what ``NumberParser.parse_decimal`` answers.

        Raises:
            NumberConstraintError: where it has more digits, written out with no exponent, than the
                ``max_length`` of the grammar that read this form.
        """
        exponent = exponent_of(self.exponent_sign, self.exponent)
        return exact_decimal(self._text(), self.integer, self.fraction, exponent, self._max_length)

    def to_float(self) -> float:
        """The ``float`` nearest the exact value: an infinity past the greatest."""
        return float(self._text())

    def _text(self) -> str:
        text = f"{self.sign or ''}{self.integer or ''}"
        if self.fraction is not None:
            text += f".{self.fraction}"
        if self.exponent is not None:
            text += f"e{self.exponent_sign or ''}{self.exponent}"
        return unseparated(text)


@dataclass(frozen=True, slots=True, init=False, match_args=False)
class SpecialValueForm(_Form):
    """
    A NaN or an infinity, such as ``-.inf``.

    Attributes:
        sign: The sign, where one is written. A NaN has none.
        special: ``'nan'`` or ``'infinity'``.
    """

    sign: Sign | None
    special: Literal["nan", "infinity"]

    def to_float(self) -> float:
        """The NaN or the infinity, as a ``float``."""
        return special_float(self.sign, self.special == "nan")


def special_float(sign: str | None, nan: bool) -> float:
    if nan:
        return math.nan
    return -math.inf if sign == "-" else math.inf


NumberForm: TypeAlias = IntegerForm | BasedIntegerForm | FloatForm | SpecialValueForm
"""The form of a ``number``: one of four, which ``match`` or ``isinstance`` tells apart."""


@dataclass(frozen=True, slots=True, init=False, match_args=False)
class RationalForm(_Form):
    """
    One integer over another, such as ``-6/4``. Two forms are equal where they are written alike, so
    ``6/4`` and ``3/2`` are two forms of one fraction.

    Attributes:
        sign: The sign, where one is written.
        numerator: The digits before the ``/``, with their separators.
        denominator: The digits after it, with theirs.
    """

    sign: Sign | None
    numerator: str
    denominator: str

    def to_fraction(self) -> Fraction:
        """The exact fraction, which ``Fraction`` holds in lowest terms."""
        return Fraction(
            signed(self.sign, digits_to_int(unseparated(self.numerator))),
            digits_to_int(unseparated(self.denominator)),
        )


@dataclass(frozen=True, slots=True)
class Complex:
    """
    An exact complex number. Python's own ``complex`` is of two floats, and rounds.

    Attributes:
        real: The real part.
        imag: The imaginary part.
    """

    real: Decimal
    imag: Decimal


@dataclass(frozen=True, slots=True, init=False, match_args=False)
class ComplexForm(_Form):
    """
    A complex number, such as ``3-4.5i`` or ``2j``.

    Attributes:
        real_sign: The real part's sign, where one is written.
        real: The real part, where there is one, its point, its exponent and its separators as
            written.
        imag_sign: The imaginary part's sign, where one is written. It always is after a real part.
        imag: The imaginary part, as ``real`` is, without its ``i`` or ``j``.
    """

    real_sign: Sign | None
    real: str | None
    imag_sign: Sign | None
    imag: str
    _max_length: int = field(repr=False, compare=False)

    def to_complex(self) -> Complex:
        """
        The exact value, each part as ``NumberParser.parse_decimal`` would read it, and 0 for a real
        part that is not written.

        Raises:
            NumberConstraintError: where either part has more digits, written out with no exponent,
                than the ``max_length`` of the grammar that read this form.
        """
        return Complex(
            self._part(self.real_sign, self.real or "0"), self._part(self.imag_sign, self.imag)
        )

    def _part(self, sign: str | None, magnitude: str) -> Decimal:
        text = unseparated(magnitude).replace("E", "e")
        digits, _, exponent = text.partition("e")
        integer, _, fraction = digits.partition(".")
        exponent_sign = exponent[:1] if exponent[:1] in ("+", "-") else None
        return exact_decimal(
            f"{sign or ''}{text}",
            integer,
            fraction,
            exponent_of(exponent_sign, exponent.lstrip("+-") or "0"),
            self._max_length,
        )
