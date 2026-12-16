"""A parser of numbers: its options, and the reads to a value."""

import math
import sys
from collections.abc import Callable
from decimal import Decimal
from functools import partial
from re import Match
from typing import Any, NamedTuple, final

from ._bounds import Bounds
from ._errors import NumberConstraintError, NumberLimitError, NumberSyntaxError
from ._exact import (
    Exact,
    based_to_int,
    digits_to_int,
    int_to_decimal,
    int_to_digits,
    nearest_float,
    of_binary,
    of_decimal,
)
from ._forms import (
    based_float,
    digits_refusal,
    exact_decimal,
    exponent_of,
    signed,
    special_float,
    unseparated,
)
from ._grammar import NumberGrammar, attempt, check_switch
from ._patterns import hex_float_format

_JSON = NumberGrammar()

# The decimal digits of the greatest integer of 64 bits.
_INT64_DIGITS = 19
_INT64_LEAST = -(2**63)
_INT64_GREATEST = 2**63 - 1


class _Binary(NamedTuple):
    """A format of IEEE 754, as ``nearest_float`` takes one."""

    bits: int
    least: int
    greatest: int


_BINARY32 = _Binary(24, -149, 128)
_BINARY64 = _Binary(53, -1074, 1024)


@final
class NumberParser:
    """
    Reads a number to a value of Python's own, and judges it by bounds. It is immutable, so it may
    be shared between threads, and two of equal options are equal.

    A bound and a step judge the exact value that the text writes, and not the ``float`` it is read
    to: ``0.30000000000000001`` is above a ``max`` of ``Decimal("0.3")``. Every read takes ``pos``
    and ``endpos`` as the reads of ``NumberGrammar`` do, and raises:

    - ``NumberSyntaxError`` if the text is no number of the grammar, or one that the type cannot
      hold;
    - ``NumberConstraintError`` if the text breaks a length of the grammar, or its value a bound or
      the step, or rounds to an infinity under ``refuse_overflow``;
    - ``NumberLimitError`` if its value is past a limit that no option moves: a 64-bit integer's
      range, or a ``Decimal``'s exponent.

    Args:
        grammar: What texts are numbers. Without one, RFC 8259's ``number``.
        allow_integral_decimals: Reads a decimal whose value is an integer, such as ``1.0`` or
            ``1e3``, to an ``int``. Without it every decimal is refused there.
        refuse_overflow: Refuses a number that rounds to an infinity, in the four reads to a
            ``float``. Without it ``1e999`` is ``inf``.
        min: The least value admitted.
        exclusive_min: A value that every one admitted is above.
        max: The greatest value admitted.
        exclusive_max: A value that every one admitted is below.
        multiple_of: A value above 0 that every one admitted is an integer multiple of.

    Raises:
        TypeError: if a bound or the step is neither an ``int`` nor a ``Decimal``, or a switch is
            not a ``bool``. A ``float`` is refused, since ``0.3`` is not three tenths.
        ValueError: if no value meets the options, if both bounds of one side are set, or if one
            has more than 1,024 digits or an exponent outside -8,192 to 8,192.
    """

    __slots__ = ("_allow_integral_decimals", "_bounds", "_grammar", "_options", "_refuse_overflow")

    _grammar: NumberGrammar
    _allow_integral_decimals: bool
    _refuse_overflow: bool
    _options: dict[str, Any]
    _bounds: Bounds | None

    def __init__(
        self,
        grammar: NumberGrammar = _JSON,
        *,
        allow_integral_decimals: bool = False,
        refuse_overflow: bool = False,
        min: int | Decimal | None = None,
        exclusive_min: int | Decimal | None = None,
        max: int | Decimal | None = None,
        exclusive_max: int | Decimal | None = None,
        multiple_of: int | Decimal | None = None,
    ) -> None:
        if not isinstance(grammar, NumberGrammar):
            raise TypeError(f"grammar must be a NumberGrammar, not {type(grammar).__name__}")
        check_switch("allow_integral_decimals", allow_integral_decimals)
        check_switch("refuse_overflow", refuse_overflow)
        self._grammar = grammar
        self._allow_integral_decimals = allow_integral_decimals
        self._refuse_overflow = refuse_overflow
        bounds = {
            "min": min,
            "exclusive_min": exclusive_min,
            "max": max,
            "exclusive_max": exclusive_max,
            "multiple_of": multiple_of,
        }
        # The options that are not the defaults.
        self._options = {name: value for name, value in bounds.items() if value is not None}
        self._bounds = Bounds(*bounds.values()) if self._options else None
        if allow_integral_decimals:
            self._options["allow_integral_decimals"] = True
        if refuse_overflow:
            self._options["refuse_overflow"] = True

    def parse_int64(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> int:
        """The number as an ``int`` that a signed integer of 64 bits holds."""
        return self._integer(text, pos, endpos, int64=True)

    def try_parse_int64(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> int | None:
        """As ``parse_int64``, with None in place of any refusal."""
        return attempt(self.parse_int64, text, pos, endpos)

    def parse_int(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> int:
        """
        The number as an ``int``. A decimal of more digits than the grammar's ``max_length``, when
        it is written out with no exponent, is refused for that.
        """
        return self._integer(text, pos, endpos, int64=False)

    def try_parse_int(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> int | None:
        """As ``parse_int``, with None in place of any refusal."""
        return attempt(self.parse_int, text, pos, endpos)

    def parse_decimal(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Decimal:
        """
        The exact number as a ``Decimal``, its places as written: ``1.50`` keeps two. No context
        rounds it. A zero has no sign, no exponent above 0 and none below -6,176. One whose leading
        digit's power of ten is outside -6,176 to 6,144 is refused as the limit ``EXPONENT``.
        """
        grammar = self._grammar
        match = grammar._read(grammar._number, text, pos, endpos)
        sign, integer, fraction, exponent_sign, exponent = match.group(
            "sign", "integer", "fraction", "exponent_sign", "exponent"
        )
        if integer is not None or fraction is not None:
            value = exact_decimal(
                sign,
                integer,
                fraction,
                exponent_of(exponent_sign, exponent),
            )
        else:
            value = int_to_decimal(signed(sign, _based(match)))
        self._judge(match)
        return value

    def try_parse_decimal(
        self, text: str, /, pos: int = 0, endpos: int = sys.maxsize
    ) -> Decimal | None:
        """As ``parse_decimal``, with None in place of any refusal."""
        return attempt(self.parse_decimal, text, pos, endpos)

    def parse_float(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> float:
        """
        The ``float`` nearest the number, ties to even. It is an infinity past the greatest float,
        unless ``refuse_overflow`` refuses that, and ``-0.0`` of a negative zero.
        """
        grammar = self._grammar
        match = grammar._read(grammar._number, text, pos, endpos)
        sign, integer, fraction = match.group("sign", "integer", "fraction")
        if integer is not None or fraction is not None:
            value = float(match.group())
        elif _is_special(match):
            self._judge(match)
            return special_float(sign, match["nan"] is not None)
        else:
            value = based_float(sign, _based(match))
        self._judge_overflow(match, value)
        self._judge(match)
        return value

    def try_parse_float(
        self, text: str, /, pos: int = 0, endpos: int = sys.maxsize
    ) -> float | None:
        """As ``parse_float``, with None in place of any refusal."""
        return attempt(self.parse_float, text, pos, endpos)

    def parse_float32(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> float:
        """
        The IEEE 754 binary32 nearest the number, as the ``float`` of the same value. It is rounded
        once, from the exact value, where a ``float`` rounded again may be another. Past the
        greatest binary32 it is an infinity, unless ``refuse_overflow`` refuses that.
        """
        grammar = self._grammar
        match = grammar._read(grammar._number, text, pos, endpos)
        if _is_special(match):
            self._judge(match)
            return special_float(match["sign"], match["nan"] is not None)
        return self._nearest(match, _magnitude(match), _BINARY32)

    def try_parse_float32(
        self, text: str, /, pos: int = 0, endpos: int = sys.maxsize
    ) -> float | None:
        """As ``parse_float32``, with None in place of any refusal."""
        return attempt(self.parse_float32, text, pos, endpos)

    def parse_hex_float(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> float:
        """
        The ``float`` nearest a hexadecimal float, ``0x1.8p3``, with the infinities and the zeros of
        ``parse_float``. No other read takes a text of this form, and this one takes no other.
        """
        return self._hex_float(text, pos, endpos, _BINARY64)

    def try_parse_hex_float(
        self, text: str, /, pos: int = 0, endpos: int = sys.maxsize
    ) -> float | None:
        """As ``parse_hex_float``, with None in place of any refusal."""
        return attempt(self.parse_hex_float, text, pos, endpos)

    def parse_hex_float32(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> float:
        """
        The IEEE 754 binary32 nearest a hexadecimal float, as the ``float`` of the same value,
        rounded once as ``parse_float32`` rounds.
        """
        return self._hex_float(text, pos, endpos, _BINARY32)

    def try_parse_hex_float32(
        self, text: str, /, pos: int = 0, endpos: int = sys.maxsize
    ) -> float | None:
        """As ``parse_hex_float32``, with None in place of any refusal."""
        return attempt(self.parse_hex_float32, text, pos, endpos)

    def _integer(self, text: str, pos: int, endpos: int, *, int64: bool) -> int:
        grammar = self._grammar
        match = grammar._read(grammar._number, text, pos, endpos)
        sign, integer, fraction, exponent = match.group("sign", "integer", "fraction", "exponent")
        if integer is None and fraction is None:
            magnitude = _based(match)
        elif fraction is None and exponent is None:
            magnitude = digits_to_int(unseparated(integer))
        else:
            magnitude = self._integral(match, int64=int64)
        value = signed(sign, magnitude)
        if int64 and not -(2**63) <= value < 2**63:
            raise _out_of_int64(match)
        if self._bounds is not None:
            self._bounds.check((value, 0, 0))
        return value

    def _integral(self, match: Match[str], *, int64: bool) -> int:
        """The integer that a decimal is, with no sign, judged before its zeros are written out."""
        integer, fraction = match.group("integer", "fraction")
        power = exponent_of(match["exponent_sign"], match["exponent"])
        digits = unseparated(f"{integer or ''}{fraction or ''}").lstrip("0")
        zeros = power - len(unseparated(fraction or ""))
        if not self._allow_integral_decimals or (
            zeros < 0 and len(digits) - len(digits.rstrip("0")) < -zeros and digits
        ):
            at = match.end("integer") if fraction is None else match.start("fraction") - 1
            raise NumberSyntaxError(
                f"a decimal, at index {at}, where an integer is read", "DECIMAL", at
            )
        if not digits:
            return 0
        count = len(digits) + zeros
        if int64:
            if count > _INT64_DIGITS:
                raise _out_of_int64(match)
        elif count > self._grammar._max_length:
            raise digits_refusal(self._grammar._max_length)
        return digits_to_int(digits[:count].ljust(count, "0"))

    def _hex_float(self, text: str, pos: int, endpos: int, binary: _Binary) -> float:
        grammar = self._grammar
        match = grammar._read(hex_float_format(grammar._switches), text, pos, endpos)
        _, integer, fraction, exponent_sign, exponent = match.groups()
        fraction = unseparated(fraction or "")
        significand = based_to_int(unseparated(integer or "") + fraction, 16)
        power = exponent_of(exponent_sign, exponent) - 4 * len(fraction)
        return self._nearest(match, of_binary(significand, power), binary)

    def _nearest(self, match: Match[str], magnitude: Exact, binary: _Binary) -> float:
        """The float nearest a number of that magnitude, judged by the options."""
        sign = match["sign"]
        value = nearest_float(magnitude, *binary)
        self._judge_overflow(match, value)
        if self._bounds is not None:
            self._bounds.check((signed(sign, magnitude[0]), *magnitude[1:]))
        return -value if sign == "-" else value

    def _judge_overflow(self, match: Match[str], value: float) -> None:
        """Refuses an infinity that a number, and no special value, was rounded to."""
        if self._refuse_overflow and math.isinf(value):
            at = match.start()
            raise NumberConstraintError(
                f"the value at index {at} rounds to an infinity", "REFUSE_OVERFLOW"
            )

    def _judge(self, match: Match[str]) -> None:
        """Judges the exact value of a ``number`` by the bounds and the step."""
        if self._bounds is None:
            return
        sign = match["sign"]
        if _is_special(match):
            self._bounds.check_special(sign, match["nan"] is not None)
        else:
            magnitude = _magnitude(match)
            self._bounds.check((signed(sign, magnitude[0]), *magnitude[1:]))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, NumberParser):
            return NotImplemented
        return self._settings() == other._settings()

    def __hash__(self) -> int:
        return hash(self._settings())

    def _settings(self) -> tuple[object, ...]:
        # A bound counts by its value, so that an ``int`` and a ``Decimal`` of one number are alike.
        bounds = None if self._bounds is None else self._bounds.settings()
        return self._grammar, self._allow_integral_decimals, self._refuse_overflow, bounds

    def __repr__(self) -> str:
        options = [f"{name}={_shown(value)}" for name, value in self._options.items()]
        return f"NumberParser({', '.join([repr(self._grammar), *options])})"

    def __reduce__(self) -> tuple[Callable[[], "NumberParser"], tuple[()]]:
        return partial(NumberParser, self._grammar, **self._options), ()


def _shown(option: object) -> str:
    # A process may have ``repr`` refuse an int of many digits.
    if isinstance(option, int) and not isinstance(option, bool):
        return f"{'-' if option < 0 else ''}{int_to_digits(abs(option))}"
    return repr(option)


def _is_special(match: Match[str]) -> bool:
    return match["infinity"] is not None or match["nan"] is not None


def _out_of_int64(match: Match[str]) -> NumberLimitError:
    at = match.start()
    bound = _INT64_LEAST if match["sign"] == "-" else _INT64_GREATEST
    return NumberLimitError(
        f"the value at index {at} is outside the range of a signed integer of 64 bits",
        "RANGE",
        bound,
        at,
    )


def _based(match: Match[str]) -> int:
    """
    The magnitude of a number that is not in decimal digits: an integer with a radix prefix. A
    special value has none, and is refused.
    """
    hexadecimal, octal, binary = match.group("hexadecimal", "octal", "binary")
    if hexadecimal is not None:
        return based_to_int(hexadecimal, 16)
    if octal is not None:
        return based_to_int(octal, 8)
    if binary is not None:
        return based_to_int(binary, 2)
    at = match.start()
    raise NumberSyntaxError(
        f"a special value at index {at} is neither an integer nor a decimal", "SPECIAL_VALUE", at
    )


def _magnitude(match: Match[str]) -> Exact:
    """The exact value of a finite ``number``, without its sign."""
    integer, fraction = match.group("integer", "fraction")
    if integer is None and fraction is None:
        return _based(match), 0, 0
    fraction = unseparated(fraction or "")
    return of_decimal(
        digits_to_int(unseparated(integer or "") + fraction),
        exponent_of(match["exponent_sign"], match["exponent"]) - len(fraction),
    )
