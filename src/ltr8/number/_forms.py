"""The forms of a text, each part as written, and the values that a form is."""

import math
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Literal, Never, TypeAlias, TypeVar

from ._errors import NumberConstraintError, NumberLimitError
from ._exact import based_to_int, digits_to_int, int_to_decimal, make_decimal
from ._fault import Fault, length_error, limit_error

Sign: TypeAlias = Literal["+", "-"]
Radix: TypeAlias = Literal[16, 8, 2]


class _Form:
    """
    What the forms share. A grammar alone makes one, so that its parts are always those of a text
    that was read, and no longer than the grammar admits.
    """

    __slots__: tuple[str, ...] = ()

    if TYPE_CHECKING:
        # No argument is of this type, and none is one too few, so a type checker refuses each call.
        def __init__(self, made_by_a_grammar_alone: Never, /) -> None: ...

    else:

        def __init__(self, *args: object, **kwargs: object) -> None:
            raise TypeError(
                f"cannot create {type(self).__name__!r} instances: a NumberGrammar does"
            )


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


# The power of ten of a non-zero decimal's leading digit that a read takes: IEEE 754 decimal128's,
# its subnormals among them, so that every finite decimal128 is read.
LEAST_EXPONENT = -6_176
GREATEST_EXPONENT = 6_144
_LEAST_EXPONENT_MAGNITUDE = -LEAST_EXPONENT
ZERO = make_decimal(False, "0", 0)


def exponent_refusal(power: int) -> NumberLimitError:
    """The refusal of a leading digit's power of ten, whose bound is the side it passed."""
    return limit_error("EXPONENT", exponent_bound(power), None)


def exponent_bound(power: int) -> int:
    return LEAST_EXPONENT if power < LEAST_EXPONENT else GREATEST_EXPONENT


def digits_refusal(max_length: int) -> NumberConstraintError:
    return length_error("MAX_LENGTH", None, max_length)


def decimal_of(
    sign: str | None, integer: str | None, fraction: str | None, exponent: int
) -> Decimal | Fault:
    """
    The decimal that those parts write: its digits and its places as written. One whose leading
    digit's power of ten is outside decimal128's is refused, as a fault, before it is built.
    """
    digits = unseparated(f"{integer or ''}{fraction or ''}").lstrip("0")
    places = len(unseparated(fraction or "")) - exponent
    if not digits:
        # A zero has no power of ten above 0, and none below decimal128's, so that none is a
        # figure the exponent's reader has cut. It has no sign either.
        return make_decimal(False, "0", -min(max(places, 0), _LEAST_EXPONENT_MAGNITUDE))
    # The digits are at most the text's, so the sum is of the digits and the exponent alone.
    power = len(digits) - 1 - places
    if not LEAST_EXPONENT <= power <= GREATEST_EXPONENT:
        return Fault("LIMIT", "EXPONENT", None, None, exponent_bound(power))
    return make_decimal(sign == "-", digits, -places)


def exact_decimal(
    sign: str | None, integer: str | None, fraction: str | None, exponent: int
) -> Decimal:
    """As ``decimal_of``, raising the limit's refusal."""
    found = decimal_of(sign, integer, fraction, exponent)
    if isinstance(found, Fault):
        raise limit_error("EXPONENT", found.bound, None)  # type: ignore[arg-type]
    return found


def part_of(sign: str | None, magnitude: str | None) -> Decimal | Fault:
    """The decimal of a part of a complex number as written, and 0 of one not written."""
    if magnitude is None:
        return ZERO
    digits, _, exponent = magnitude.lower().partition("e")
    integer, _, fraction = digits.partition(".")
    exponent_sign = exponent[:1] if exponent[:1] in ("+", "-") else None
    return decimal_of(
        sign, integer, fraction, exponent_of(exponent_sign, exponent.lstrip("+-") or "0")
    )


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
        return int_to_decimal(self.value)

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
        return signed(self.sign, based_to_int(self.digits, self.radix))

    def to_decimal(self) -> Decimal:
        """The integer, as a ``Decimal``."""
        return int_to_decimal(self.value)

    def to_float(self) -> float:
        """The ``float`` nearest the integer: an infinity past the greatest, and ``-0.0`` of -0."""
        return based_float(self.sign, based_to_int(self.digits, self.radix))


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
        The exact value, with its places as written: what ``DecimalFormat.read`` answers.

        Raises:
            NumberLimitError: ``'EXPONENT'``, where the power of ten of its leading digit is
                outside decimal128's, -6,176 to 6,144.
        """
        exponent = exponent_of(self.exponent_sign, self.exponent)
        return exact_decimal(self.sign, self.integer, self.fraction, exponent)

    def to_float(self) -> float:
        """The ``float`` nearest the exact value: an infinity past the greatest."""
        text = f"{self.sign or ''}{self.integer or ''}"
        if self.fraction is not None:
            text += f".{self.fraction}"
        if self.exponent is not None:
            text += f"e{self.exponent_sign or ''}{self.exponent}"
        return float(text)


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
    A complex number: a real and an imaginary part, ``3-4.5i``; an imaginary part alone, ``2j``;
    or a real part alone, ``42``, a complex number whose imaginary part is zero.

    Attributes:
        real_sign: The real part's sign, where one is written.
        real: The real part, where there is one, its point, its exponent and its separators as
            written.
        imag_sign: The imaginary part's sign, where one is written. It always is after a real part.
        imag: The imaginary part, where there is one, as ``real`` is, without its ``i`` or ``j``.
    """

    real_sign: Sign | None
    real: str | None
    imag_sign: Sign | None
    imag: str | None

    def to_complex(self) -> Complex:
        """
        The exact value, each part as ``DecimalFormat`` reads it, and 0 for a part that is not
        written.

        Raises:
            NumberLimitError: ``'EXPONENT'``, where the power of ten of either part's leading
                digit is outside decimal128's, -6,176 to 6,144.
        """
        found = complex_of(self.real_sign, self.real, self.imag_sign, self.imag)
        if isinstance(found, Fault):
            raise limit_error("EXPONENT", found.bound, None)  # type: ignore[arg-type]
        return found


def complex_of(
    real_sign: str | None, real: str | None, imag_sign: str | None, imag: str | None
) -> Complex | Fault:
    """The complex number of the parts as written, or the fault of the first past the limit."""
    real_part = part_of(real_sign, real)
    if isinstance(real_part, Fault):
        return real_part
    imag_part = part_of(imag_sign, imag)
    if isinstance(imag_part, Fault):
        return imag_part
    return Complex(real_part, imag_part)


def _equal(self: object, other: object) -> bool:
    """Equal where the other is of the same type, by its real type, and alike in every part."""
    if type(other) is not type(self):
        return NotImplemented  # type: ignore[no-any-return]
    names: tuple[str, ...] = type(self).__slots__  # type: ignore[attr-defined]
    mine = tuple(getattr(self, name) for name in names)
    theirs = tuple(getattr(other, name) for name in names)
    return bool(mine == theirs)


# The dataclass's own ``__eq__`` asks ``other.__class__``, which an object can claim falsely. Each
# keeps the hash the dataclass made.
for _kind in (
    IntegerForm,
    BasedIntegerForm,
    FloatForm,
    SpecialValueForm,
    RationalForm,
    Complex,
    ComplexForm,
):
    _kind.__eq__ = _equal  # type: ignore[method-assign]
del _kind
