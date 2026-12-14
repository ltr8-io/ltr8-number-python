"""A grammar of numbers: its options, and the reads to a form."""

import sys
from collections.abc import Callable
from functools import partial
from operator import index
from re import Match
from typing import Any, TypeVar, final

from ._errors import NumberConstraintError, NumberError, NumberSyntaxError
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
from ._patterns import (
    Format,
    Switches,
    complex_format,
    number_format,
    rational_format,
)
from ._utf8_length import is_longer_than, is_shorter_than

_DEFAULT_MAX_LENGTH = 128
_GREATEST_MAX_LENGTH = 1_024

_T = TypeVar("_T")


def attempt(read: Callable[[str, int, int], _T], text: str, pos: int, endpos: int) -> _T | None:
    """What ``read`` answers, with None in place of its refusal."""
    try:
        return read(text, pos, endpos)
    except NumberError:
        return None


def _span(text: str, pos: int, endpos: int) -> tuple[int, int]:
    """
    The range of ``text`` that ``pos`` and ``endpos`` give, each held to the text as ``re`` holds
    it. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``.
    """
    if not isinstance(text, str):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    size = str.__len__(text)
    start = min(max(index(pos), 0), size)
    return start, max(min(index(endpos), size), start)


def _syntax_error(text: str, at: int, end: int) -> NumberSyntaxError:
    if at == end:
        return NumberSyntaxError(
            f"the text ends at index {at}, before the number is complete", "END", at
        )
    # By ``str``'s own method: a subclass's ``__getitem__`` and ``__repr__`` are its own, and a
    # message shows the character of the text.
    found = str.__getitem__(text, at)
    return NumberSyntaxError(f"no number goes on with {found!a} at index {at}", "CHARACTER", at)


def check_switch(name: str, value: object) -> None:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a bool, not {type(value).__name__}")


def _check_length(name: str, value: object) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")


@final
class NumberGrammar:
    """
    What texts are numbers. With no option it is exactly the ``number`` of RFC 8259, JSON's, and
    each switch admits more. It is immutable, so it may be shared between threads, and two of the
    same options are equal.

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
        min_length: The least length of a text, in bytes of UTF-8.
        max_length: The greatest length of a text, in bytes of UTF-8, from 1 to 1,024. It also
            bounds the digits of an ``int`` or a ``Decimal`` written out with no exponent.

    Raises:
        TypeError: if a switch is not a ``bool``, or a length is not an ``int``.
        ValueError: if ``min_length`` is below 0 or above ``max_length``, or ``max_length`` is not
            from 1 to 1,024.
    """

    __slots__ = ("_max_length", "_min_length", "_number", "_switches")

    _switches: Switches
    _min_length: int
    _max_length: int
    _number: Format

    def __init__(
        self,
        *,
        allow_plus_sign: bool = False,
        allow_leading_point: bool = False,
        allow_separators: bool = False,
        allow_radix_prefixes: bool = False,
        allow_special_values: bool = False,
        min_length: int = 0,
        max_length: int = _DEFAULT_MAX_LENGTH,
    ) -> None:
        check_switch("allow_plus_sign", allow_plus_sign)
        check_switch("allow_leading_point", allow_leading_point)
        check_switch("allow_separators", allow_separators)
        check_switch("allow_radix_prefixes", allow_radix_prefixes)
        check_switch("allow_special_values", allow_special_values)
        _check_length("min_length", min_length)
        _check_length("max_length", max_length)
        if not 1 <= max_length <= _GREATEST_MAX_LENGTH:
            raise ValueError(f"max_length must be from 1 to {_GREATEST_MAX_LENGTH}")
        if min_length < 0:
            raise ValueError("min_length must not be negative")
        if min_length > max_length:
            raise ValueError(f"min_length must not be above max_length, which is {max_length}")
        self._switches = Switches(
            allow_plus_sign,
            allow_leading_point,
            allow_separators,
            allow_radix_prefixes,
            allow_special_values,
        )
        self._min_length = min_length
        self._max_length = max_length
        self._number = number_format(self._switches)

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> NumberForm:
        """
        The form of the number that ``text`` is, each part as written.

        Raises:
            NumberSyntaxError: if it is no number of this grammar.
            NumberConstraintError: if it is shorter than ``min_length`` or longer than
                ``max_length``, which is judged first.
        """
        sign, integer, fraction, exponent_sign, exponent, hexadecimal, octal, binary, inf, nan = (
            self._read(self._number, text, pos, endpos).groups()
        )
        if integer is not None or fraction is not None:
            if fraction is None and exponent is None:
                return form_of(IntegerForm, sign, integer)
            return form_of(
                FloatForm, sign, integer, fraction, exponent_sign, exponent, self._max_length
            )
        if inf is not None or nan is not None:
            return form_of(SpecialValueForm, sign, "nan" if inf is None else "infinity")
        radix = 16 if hexadecimal else 8 if octal else 2
        return form_of(BasedIntegerForm, sign, radix, hexadecimal or octal or binary)

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> NumberForm | None:
        """As ``parse``, with None in place of either refusal."""
        return attempt(self.parse, text, pos, endpos)

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` would read ``text``."""
        return attempt(partial(self._read, self._number), text, pos, endpos) is not None

    def parse_rational(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> RationalForm:
        """
        The form of the rational that ``text`` is: one integer over another, such as ``-6/4``.

        Raises:
            NumberSyntaxError: if it is no rational, one whose denominator is 0 among them.
            NumberConstraintError: for its length, as ``parse``.
        """
        match = self._read(rational_format(self._switches), text, pos, endpos)
        return form_of(RationalForm, *match.groups())

    def try_parse_rational(
        self, text: str, /, pos: int = 0, endpos: int = sys.maxsize
    ) -> RationalForm | None:
        """As ``parse_rational``, with None in place of either refusal."""
        return attempt(self.parse_rational, text, pos, endpos)

    def parse_complex(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> ComplexForm:
        """
        The form of the complex number that ``text`` is, such as ``3-4.5i`` or ``2j``.

        Raises:
            NumberSyntaxError: if it is no complex number, a text of a real part alone among them.
            NumberConstraintError: for its length, as ``parse``.
        """
        match = self._read(complex_format(self._switches), text, pos, endpos)
        sign, first, second_sign, second = match.groups()
        parts = (None, None, sign, first) if second is None else (sign, first, second_sign, second)
        return form_of(ComplexForm, *parts, self._max_length)

    def try_parse_complex(
        self, text: str, /, pos: int = 0, endpos: int = sys.maxsize
    ) -> ComplexForm | None:
        """As ``parse_complex``, with None in place of either refusal."""
        return attempt(self.parse_complex, text, pos, endpos)

    def scan(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> int:
        """
        Where the number that begins at ``pos`` ends, as an index into ``text``, whatever follows
        it. The number is the longest that the text may begin, so ``1.x`` is refused at its ``x``
        and not read as ``1``. No length limits a scan, and its time is linear in what it reads.

        Raises:
            NumberSyntaxError: if no number begins there.
        """
        start, end = _span(text, pos, endpos)
        stop = self._opening_end(self._number, text, start, end)
        if self._number.whole.fullmatch(text, start, stop) is None:
            raise _syntax_error(text, stop, end)
        return stop

    def try_scan(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> int | None:
        """As ``scan``, with None in place of its refusal."""
        return attempt(self.scan, text, pos, endpos)

    def _read(self, form: Format, text: str, pos: int, endpos: int) -> Match[str]:
        """The match of the format, or the refusal of the text's length or of its form."""
        start, end = _span(text, pos, endpos)
        if self._min_length and is_shorter_than(text, start, end, self._min_length):
            raise NumberConstraintError(
                f"the text is shorter than the minimum length of {self._min_length} in UTF-8 bytes",
                "MIN_LENGTH",
            )
        if is_longer_than(text, start, end, self._max_length):
            raise NumberConstraintError(
                f"the text is longer than the maximum length of {self._max_length} in UTF-8 bytes",
                "MAX_LENGTH",
            )
        match = form.whole.fullmatch(text, start, end)
        if match is None:
            raise _syntax_error(text, self._opening_end(form, text, start, end), end)
        return match

    @staticmethod
    def _opening_end(form: Format, text: str, start: int, end: int) -> int:
        opening = form.opening.match(text, start, end)
        if opening is None:
            raise AssertionError("the opening of a format matches every text")
        return opening.end()

    def _options(self) -> dict[str, Any]:
        """The options that are not the defaults."""
        names = [f"allow_{name}" for name in Switches._fields]
        options: dict[str, Any] = {
            name: True for name, on in zip(names, self._switches, strict=True) if on
        }
        if self._min_length:
            options["min_length"] = self._min_length
        if self._max_length != _DEFAULT_MAX_LENGTH:
            options["max_length"] = self._max_length
        return options

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, NumberGrammar):
            return NotImplemented
        return self._settings() == other._settings()

    def __hash__(self) -> int:
        return hash(self._settings())

    def _settings(self) -> tuple[Switches, int, int]:
        return self._switches, self._min_length, self._max_length

    def __repr__(self) -> str:
        options = ", ".join(f"{name}={value}" for name, value in self._options().items())
        return f"NumberGrammar({options})"

    def __reduce__(self) -> tuple[Callable[[], "NumberGrammar"], tuple[()]]:
        return partial(NumberGrammar, **self._options()), ()
