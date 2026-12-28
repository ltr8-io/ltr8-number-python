"""A grammar of numbers: its options, the judgement of a text, and the reads to a form."""

import sys
from collections.abc import Callable
from functools import partial
from operator import index
from re import Match, Pattern
from typing import Any, final

from ._fault import Fault, error_of, opening_fault, syntax_fault
from ._forms import (
    BasedIntegerForm,
    ComplexForm,
    FloatForm,
    IntegerForm,
    NumberForm,
    RationalForm,
    SpecialValueForm,
    form_of,
)
from ._kind import is_a
from ._patterns import (
    Format,
    Switches,
    complex_format,
    hex_float_format,
    number_format,
    rational_format,
    special_value,
)

DEFAULT_MAX_LENGTH = 128
GREATEST_MAX_LENGTH = 1_024
_MOST_DIGITS = 1_024
_END = sys.maxsize


def span(text: object, pos: object, endpos: object) -> tuple[int, int]:
    """
    The range of ``text`` that ``pos`` and ``endpos`` give, each held to the text as ``re`` holds
    it. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``. Each is an index as the
    host takes one, by ``operator.index``, once, as ``re`` does: an ``int``, a ``bool`` among them,
    or an object of ``__index__``, whose answer is a plain ``int``.
    """
    if not is_a(text, str):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    size = str.__len__(text)
    start = min(max(index(pos), 0), size)  # type: ignore[arg-type]
    return start, max(min(index(endpos), size), start)  # type: ignore[arg-type]


def check_switch(name: str, value: object) -> bool:
    if not is_a(value, bool):
        raise TypeError(f"{name} must be a bool, not {type(value).__name__}")
    return value


def check_figure(name: str, value: object) -> int:
    """A figure as a plain ``int``: a ``bool`` is none."""
    if not is_a(value, int) or is_a(value, bool):
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    return int.__index__(value)


def _digit_bound(name: str, value: object) -> int | None:
    if value is None:
        return None
    figure = check_figure(name, value)
    if not 1 <= figure <= _MOST_DIGITS:
        raise ValueError(f"{name} must be from 1 to {_MOST_DIGITS}")
    return figure


def _is_digit(character: str) -> bool:
    return "0" <= character <= "9"


@final
class NumberGrammar:
    """
    What texts are numbers. With no option it is exactly the ``number`` of RFC 8259, JSON's: each
    switch named ``allow_`` admits more, and ``refuse_exponent`` and the bounds on digits admit
    less. It is immutable, so it may be shared between threads, and two of the same options are
    equal.

    Every read takes ``pos`` and ``endpos``, as ``re.Pattern.match`` does, to read a part of a
    larger text with no copy of the rest. The whole part has to be a number, and an index counts
    from the start of the text and not from ``pos``.

    Args:
        allow_plus_sign: Admits a ``+`` before a number: ``+1``.
        allow_leading_point: Admits a decimal that begins with its point: ``.5``.
        allow_separators: Admits a ``_`` between two digits: ``1_000``.
        allow_radix_prefixes: Admits integers in hexadecimal, octal and binary: ``0xff``, ``0o17``,
            ``0b11``.
        allow_special_values: Admits ``.nan``, and ``.inf`` and ``.infinity`` with a sign or none.
            Without it a special value whole is refused for what it is, ``NAN`` or ``INFINITY``.
        allow_leading_zeros: Admits zeros before the digits of an integer part, read in decimal:
            ``042`` is 42, and a rational's denominator ``02``, which stays above zero.
        refuse_exponent: Reads no exponent of ``e`` or ``E``: ``1e5`` is refused at its ``e``.
        max_integer_digits: The most digits of a number with no point and no exponent, 1 to
            1,024, and of the integer part of a decimal where ``max_decimal_integer_digits`` is
            unset. Every digit written counts, leading zeros among them, and no separator.
        max_decimal_integer_digits: The most digits of the integer part of a decimal, a number
            with a point or an exponent, 1 to 1,024, and at most ``max_integer_digits``.
        max_fraction_digits: The most digits after a decimal's point, 1 to 1,024.
        min_length: The least length of a text, in code points.
        max_length: The greatest length of a text, in code points, from 1 to 1,024. It also
            bounds the digits of an ``int`` written out with no exponent.

    A bound on digits holds ``parse`` and ``scan`` and every typed read of a number, and no
    rational, complex number, hexadecimal float, based integer or special value. A digit past one
    is refused ``CHARACTER``, at it, as any character the grammar does not read.

    Raises:
        TypeError: if a switch is not a ``bool``, or a length or a bound is not an ``int``.
        ValueError: if ``min_length`` is below 0 or above ``max_length``, ``max_length`` is not
            from 1 to 1,024, a bound on digits is not from 1 to 1,024, or
            ``max_decimal_integer_digits`` is above ``max_integer_digits``.
    """

    __slots__ = (
        "_bounded",
        "_decimal_digits",
        "_fraction_digits",
        "_integer_digits",
        "_max_decimal_integer_digits",
        "_max_length",
        "_min_length",
        "_number",
        "_specials",
        "_switches",
        "_with_specials",
    )

    _switches: Switches
    _min_length: int
    _max_length: int
    _integer_digits: int | None
    _max_decimal_integer_digits: int | None
    _decimal_digits: int | None
    _fraction_digits: int | None
    _bounded: bool
    _number: Format
    _with_specials: Format
    _specials: Pattern[str]

    def __init__(
        self,
        *,
        allow_plus_sign: bool = False,
        allow_leading_point: bool = False,
        allow_separators: bool = False,
        allow_radix_prefixes: bool = False,
        allow_special_values: bool = False,
        allow_leading_zeros: bool = False,
        refuse_exponent: bool = False,
        max_integer_digits: int | None = None,
        max_decimal_integer_digits: int | None = None,
        max_fraction_digits: int | None = None,
        min_length: int = 0,
        max_length: int = DEFAULT_MAX_LENGTH,
    ) -> None:
        switches = Switches(
            check_switch("allow_plus_sign", allow_plus_sign),
            check_switch("allow_leading_point", allow_leading_point),
            check_switch("allow_separators", allow_separators),
            check_switch("allow_radix_prefixes", allow_radix_prefixes),
            check_switch("allow_special_values", allow_special_values),
            check_switch("allow_leading_zeros", allow_leading_zeros),
            check_switch("refuse_exponent", refuse_exponent),
        )
        integer_digits = _digit_bound("max_integer_digits", max_integer_digits)
        decimal_digits = _digit_bound("max_decimal_integer_digits", max_decimal_integer_digits)
        fraction_digits = _digit_bound("max_fraction_digits", max_fraction_digits)
        if (
            integer_digits is not None
            and decimal_digits is not None
            and decimal_digits > integer_digits
        ):
            raise ValueError(
                "max_decimal_integer_digits must not be above max_integer_digits,"
                f" which is {integer_digits}"
            )
        least = check_figure("min_length", min_length)
        most = check_figure("max_length", max_length)
        if not 1 <= most <= GREATEST_MAX_LENGTH:
            raise ValueError(f"max_length must be from 1 to {GREATEST_MAX_LENGTH}")
        if least < 0:
            raise ValueError("min_length must not be negative")
        if least > most:
            raise ValueError(f"min_length must not be above max_length, which is {most}")
        setting = object.__setattr__
        setting(self, "_switches", switches)
        setting(self, "_min_length", least)
        setting(self, "_max_length", most)
        setting(self, "_integer_digits", integer_digits)
        setting(self, "_max_decimal_integer_digits", decimal_digits)
        # The bound on a decimal's integer part: its own, or the integer's where it is unset.
        setting(
            self, "_decimal_digits", integer_digits if decimal_digits is None else decimal_digits
        )
        setting(self, "_fraction_digits", fraction_digits)
        setting(
            self,
            "_bounded",
            integer_digits is not None or decimal_digits is not None or fraction_digits is not None,
        )
        setting(self, "_number", number_format(switches))
        setting(self, "_with_specials", number_format(switches._replace(special_values=True)))
        setting(self, "_specials", special_value(switches.plus_sign))

    # The options.

    @property
    def allow_plus_sign(self) -> bool:
        return self._switches.plus_sign

    @property
    def allow_leading_point(self) -> bool:
        return self._switches.leading_point

    @property
    def allow_separators(self) -> bool:
        return self._switches.separators

    @property
    def allow_radix_prefixes(self) -> bool:
        return self._switches.radix_prefixes

    @property
    def allow_special_values(self) -> bool:
        return self._switches.special_values

    @property
    def allow_leading_zeros(self) -> bool:
        return self._switches.leading_zeros

    @property
    def refuse_exponent(self) -> bool:
        return self._switches.refuse_exponent

    @property
    def max_integer_digits(self) -> int | None:
        return self._integer_digits

    @property
    def max_decimal_integer_digits(self) -> int | None:
        return self._max_decimal_integer_digits

    @property
    def max_fraction_digits(self) -> int | None:
        return self._fraction_digits

    @property
    def min_length(self) -> int:
        return self._min_length

    @property
    def max_length(self) -> int:
        return self._max_length

    # The reads.

    def parse(self, text: str, /, pos: int = 0, endpos: int = _END) -> NumberForm:
        """
        The form of the number that ``text`` is, each part as written.

        Raises:
            NumberSyntaxError: if it is no number of this grammar.
            NumberConstraintError: if it is shorter than ``min_length`` or longer than
                ``max_length``, which is judged first.
        """
        start, end = span(text, pos, endpos)
        found = self._judge_number(text, start, end)
        if isinstance(found, Fault):
            raise error_of(found)
        return number_form(found)

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = _END) -> NumberForm | None:
        """As ``parse``, with None in place of either refusal."""
        start, end = span(text, pos, endpos)
        found = self._judge_number(text, start, end)
        return None if isinstance(found, Fault) else number_form(found)

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether ``parse`` would read ``text``."""
        start, end = span(text, pos, endpos)
        return not isinstance(self._judge_number(text, start, end), Fault)

    def parse_rational(self, text: str, /, pos: int = 0, endpos: int = _END) -> RationalForm:
        """
        The form of the rational that ``text`` is: one integer over another, such as ``-6/4``.

        Raises:
            NumberSyntaxError: if it is no rational, one whose denominator is 0 among them.
            NumberConstraintError: for its length, as ``parse``.
        """
        start, end = span(text, pos, endpos)
        found = self._judge_rational(text, start, end)
        if isinstance(found, Fault):
            raise error_of(found)
        return rational_form(found)

    def try_parse_rational(
        self, text: str, /, pos: int = 0, endpos: int = _END
    ) -> RationalForm | None:
        """As ``parse_rational``, with None in place of either refusal."""
        start, end = span(text, pos, endpos)
        found = self._judge_rational(text, start, end)
        return None if isinstance(found, Fault) else rational_form(found)

    def parse_complex(self, text: str, /, pos: int = 0, endpos: int = _END) -> ComplexForm:
        """
        The form of the complex number that ``text`` is: a real and an imaginary part, ``3-4.5i``;
        an imaginary part alone, ``2j``; or a real part alone, ``42``.

        Raises:
            NumberSyntaxError: if it is no complex number.
            NumberConstraintError: for its length, as ``parse``.
        """
        start, end = span(text, pos, endpos)
        found = self._judge_complex(text, start, end)
        if isinstance(found, Fault):
            raise error_of(found)
        return complex_form(found)

    def try_parse_complex(
        self, text: str, /, pos: int = 0, endpos: int = _END
    ) -> ComplexForm | None:
        """As ``parse_complex``, with None in place of either refusal."""
        start, end = span(text, pos, endpos)
        found = self._judge_complex(text, start, end)
        return None if isinstance(found, Fault) else complex_form(found)

    def scan(self, text: str, /, pos: int = 0, endpos: int = _END) -> int:
        """
        Where the number that begins at ``pos`` ends, as an index into ``text``, whatever follows
        it. The number is the longest that the text may begin, so ``1.x`` is refused at its ``x``
        and not read as ``1``. A scan never ends between two digits that a bound on digits parts,
        nor before a point or an exponent that one refuses: it is refused there. No length limits a
        scan, and its time is linear in what it reads.

        Raises:
            NumberSyntaxError: if no number begins there.
        """
        start, end = span(text, pos, endpos)
        found = self._judge_scan(text, start, end)
        if isinstance(found, Fault):
            raise error_of(found)
        return found

    def try_scan(self, text: str, /, pos: int = 0, endpos: int = _END) -> int | None:
        """As ``scan``, with None in place of its refusal."""
        start, end = span(text, pos, endpos)
        found = self._judge_scan(text, start, end)
        return None if isinstance(found, Fault) else found

    # The judgements, each of a range already held to the text. None makes an exception.

    def _length(self, start: int, end: int) -> Fault | None:
        length = end - start
        if length < self._min_length:
            return Fault("LENGTH", "MIN_LENGTH", None, length, self._min_length)
        if length > self._max_length:
            return Fault("LENGTH", "MAX_LENGTH", None, length, self._max_length)
        return None

    def _special(self, text: str, start: int, end: int) -> Fault | None:
        """
        The refusal of a special value whole that ``number`` would read with
        ``allow_special_values``, where a read takes none: ``NAN`` or ``INFINITY`` without that
        switch, and ``SPECIAL_VALUE`` with it.
        """
        found = self._specials.fullmatch(text, start, end)
        if found is None:
            return None
        if self._switches.special_values:
            return syntax_fault("SPECIAL_VALUE", start)
        return syntax_fault("NAN" if found["nan"] is not None else "INFINITY", start)

    def _judge_number(self, text: str, start: int, end: int) -> Match[str] | Fault:
        """The match of ``number`` over the range, or why it is none."""
        fault = self._length(start, end)
        if fault is not None:
            return fault
        found = self._number.whole.fullmatch(text, start, end)
        if found is not None:
            if not self._bounded:
                return found
            past = self._past_bound(text, start, end)
            if past is None:
                return found
            return syntax_fault("CHARACTER", past)
        if not self._switches.special_values:
            fault = self._special(text, start, end)
            if fault is not None:
                return fault
        return self._refused(self._number, text, start, end)

    def _judge_rational(self, text: str, start: int, end: int) -> Match[str] | Fault:
        fault = self._length(start, end)
        if fault is not None:
            return fault
        form = rational_format(self._switches)
        found = form.whole.fullmatch(text, start, end)
        if found is not None:
            if self._switches.leading_zeros and _zeros(found["denominator"]):
                return syntax_fault("CHARACTER", found.start("denominator"))
            return found
        fault = self._special(text, start, end)
        if fault is not None:
            return fault
        stop = opening_end(form, text, start, end)
        if self._switches.leading_zeros:
            slash = str.find(text, "/", start, stop)
            # A run of zeros the grammar read whole, which ends in a digit and is followed by no
            # digit, since the run took every one, nor by a separator, since the run took one.
            if (
                slash >= 0
                and slash + 1 < stop
                and _is_digit(str.__getitem__(text, stop - 1))
                and _zeros(str.__getitem__(text, slice(slash + 1, stop)))
            ):
                return syntax_fault("CHARACTER", slash + 1)
        return opening_fault(stop, end)

    def _judge_complex(self, text: str, start: int, end: int) -> Match[str] | Fault:
        fault = self._length(start, end)
        if fault is not None:
            return fault
        form = complex_format(self._switches)
        found = form.whole.fullmatch(text, start, end)
        if found is not None:
            return found
        fault = self._special(text, start, end)
        if fault is not None:
            return fault
        return opening_fault(opening_end(form, text, start, end), end)

    def _judge_hex_float(self, text: str, start: int, end: int) -> Match[str] | Fault:
        fault = self._length(start, end)
        if fault is not None:
            return fault
        form = hex_float_format(self._switches)
        found = form.whole.fullmatch(text, start, end)
        if found is not None:
            return found
        fault = self._special(text, start, end)
        if fault is not None:
            return fault
        return opening_fault(opening_end(form, text, start, end), end)

    def _judge_scan(self, text: str, start: int, end: int) -> int | Fault:
        """Where the number that opens the range ends, or why none does."""
        if not self._switches.special_values and self._may_be_special(text, start, end):
            # A special value that a scan with the switch would end after is refused for itself.
            stop = opening_end(self._with_specials, text, start, end)
            found = self._with_specials.whole.fullmatch(text, start, stop)
            if found is not None and (found["nan"] is not None or found["infinity"] is not None):
                return syntax_fault("NAN" if found["nan"] is not None else "INFINITY", start)
        stop = opening_end(self._number, text, start, end)
        if self._bounded:
            past = self._past_bound(text, start, stop)
            if past is not None:
                return syntax_fault("CHARACTER", past)
        if self._number.whole.fullmatch(text, start, stop) is None:
            return opening_fault(stop, end)
        return stop

    @staticmethod
    def _may_be_special(text: str, start: int, end: int) -> bool:
        """Whether the range opens with a point after one sign or none, as a special value does."""
        at = start + 1 if start < end and str.__getitem__(text, start) in "+-" else start
        return at < end and str.__getitem__(text, at) == "."

    def _refused(self, form: Format, text: str, start: int, end: int) -> Fault:
        stop = opening_end(form, text, start, end)
        if self._bounded:
            past = self._past_bound(text, start, stop)
            if past is not None:
                return syntax_fault("CHARACTER", past)
        return opening_fault(stop, end)

    def _past_bound(  # noqa: PLR0911 -- each way a run passes its bound
        self, text: str, start: int, stop: int
    ) -> int | None:
        """
        The index of the first character in the range, a prefix of a ``number`` with no bound,
        that the bounds on digits refuse: a digit past a run's bound, a separator after the last
        digit a bound admits, or a point or an exponent's letter after more integer digits than a
        decimal's bound. None where there is none. A based integer and a special value have none.
        """
        at = start
        if at < stop and str.__getitem__(text, at) in "+-":
            at += 1
        if self._switches.radix_prefixes and str.startswith(text, ("0x", "0o", "0b"), at, stop):
            return None
        most = self._integer_digits
        count = 0
        while at < stop:
            character = str.__getitem__(text, at)
            if _is_digit(character) or character == "_":
                if most is not None and count == most:
                    return at
                count += character != "_"
                at += 1
            else:
                break
        if at >= stop:
            return None
        character = str.__getitem__(text, at)
        if character in ".eE" and self._decimal_digits is not None and count > self._decimal_digits:
            return at
        if character != ".":
            return None
        at += 1
        most = self._fraction_digits
        count = 0
        while at < stop:
            character = str.__getitem__(text, at)
            if not (_is_digit(character) or character == "_"):
                break
            if most is not None and count == most:
                return at
            count += character != "_"
            at += 1
        return None

    # What makes two alike.

    def _given(self) -> dict[str, Any]:
        """The options that are not the defaults, by their names."""
        names = [
            "allow_plus_sign",
            "allow_leading_point",
            "allow_separators",
            "allow_radix_prefixes",
            "allow_special_values",
            "allow_leading_zeros",
            "refuse_exponent",
        ]
        options: dict[str, Any] = {
            name: True for name, on in zip(names, self._switches, strict=True) if on
        }
        for name, bound in (
            ("max_integer_digits", self._integer_digits),
            ("max_decimal_integer_digits", self._max_decimal_integer_digits),
            ("max_fraction_digits", self._fraction_digits),
        ):
            if bound is not None:
                options[name] = bound
        if self._min_length:
            options["min_length"] = self._min_length
        if self._max_length != DEFAULT_MAX_LENGTH:
            options["max_length"] = self._max_length
        return options

    def _settings(self) -> tuple[object, ...]:
        return (
            self._switches,
            self._integer_digits,
            self._max_decimal_integer_digits,
            self._fraction_digits,
            self._min_length,
            self._max_length,
        )

    def __eq__(self, other: object) -> bool:
        if not is_a(other, NumberGrammar):
            return NotImplemented
        return self._settings() == other._settings()

    def __hash__(self) -> int:
        return hash((NumberGrammar, *self._settings()))

    def __repr__(self) -> str:
        options = ", ".join(f"{name}={value!r}" for name, value in self._given().items())
        return f"NumberGrammar({options})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a NumberGrammar does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a NumberGrammar does not change")

    def __reduce__(self) -> tuple[Callable[[], "NumberGrammar"], tuple[()]]:
        return partial(NumberGrammar, **self._given()), ()


def opening_end(form: Format, text: str, start: int, end: int) -> int:
    opening = form.opening.match(text, start, end)
    if opening is None:
        raise AssertionError("the opening of a format matches every text")
    return opening.end()


def _zeros(digits: str) -> bool:
    """Whether a run of digits, its separators among them, holds no digit but zero."""
    return not str.strip(digits, "0_")


def number_form(found: Match[str]) -> NumberForm:
    sign, integer, fraction, exponent_sign, exponent, hexadecimal, octal, binary, inf, nan = (
        found.groups()
    )
    if integer is not None or fraction is not None:
        if fraction is None and exponent is None:
            return form_of(IntegerForm, sign, integer)
        return form_of(FloatForm, sign, integer, fraction, exponent_sign, exponent)
    if inf is not None or nan is not None:
        return form_of(SpecialValueForm, sign, "nan" if inf is None else "infinity")
    radix = 16 if hexadecimal else 8 if octal else 2
    return form_of(BasedIntegerForm, sign, radix, hexadecimal or octal or binary)


def rational_form(found: Match[str]) -> RationalForm:
    return form_of(RationalForm, *found.groups())


def complex_form(found: Match[str]) -> ComplexForm:
    sign, first, second_sign, second, unit = found.groups()
    if second is not None:
        return form_of(ComplexForm, sign, first, second_sign, second)
    if unit is not None:
        return form_of(ComplexForm, None, None, sign, first)
    return form_of(ComplexForm, sign, first, None, None)
