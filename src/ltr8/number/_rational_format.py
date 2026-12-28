"""The format of a rational: the read of one integer over another, and the write of one."""

from collections.abc import Callable
from fractions import Fraction
from typing import Any, ClassVar, Protocol, final

from ._base import END, Format, T, checked_value, made
from ._errors import LengthConstraint, Reason
from ._exact import digits_to_int
from ._fault import Fault
from ._forms import signed, unseparated
from ._grammar import DEFAULT_MAX_LENGTH, span
from ._kind import is_a
from ._spell import spell_rational

# The terms of a ``Fraction``, by the class's own properties: a subclass's are its own, and are
# never called.
_NUMERATOR = Fraction.numerator.fget  # type: ignore[attr-defined]
_DENOMINATOR = Fraction.denominator.fget  # type: ignore[attr-defined]


@final
class RationalFormat(Format):
    """
    Reads a ``rational``, one integer over another such as ``-6/4``, and writes one back, under
    one set of options. It is immutable, holds nothing of a read, and may be shared between
    threads as freely as the refusals it is made with; the library's may.

    The library does not reduce a rational. ``read`` answers a ``fractions.Fraction``, which
    Python reduces, so ``6/4`` is ``Fraction(3, 2)``; ``read_value`` hands the two terms as they
    are written, 6 and 4. ``write`` writes the terms a ``Fraction`` holds, which the host reduced;
    ``write_value`` writes the terms it is given, as they are. A rational holds no bound, no step
    and no size, and the bounds on digits hold none: a read judges the length and the form alone,
    and a write its text's length. A denominator of zeros alone is refused at its start.

    Args:
        allow_plus_sign, allow_leading_point, allow_separators, allow_radix_prefixes,
        allow_special_values, allow_leading_zeros, refuse_exponent, max_integer_digits,
        max_decimal_integer_digits, max_fraction_digits, min_length, max_length: The grammar,
            as ``NumberGrammar`` takes them. ``allow_special_values`` changes only the reason a
            special value whole is refused for: ``SPECIAL_VALUE`` with it, and ``NAN`` or
            ``INFINITY`` without.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if an option is of the wrong type, or a refusal lacks a method it must have.
        ValueError: if a figure is out of its range.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``RationalFormat`` raises in place of a rational, as an
        ``IntegerFormat.ReadRefusal`` is called.
        """

        def syntax(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "RationalFormat",
            reason: Reason,
            index: int,
            /,
        ) -> Exception:
            """The range is no rational: why, and where, into ``text``."""
            ...

        def length(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "RationalFormat",
            constraint: LengthConstraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The range's length breaks ``constraint``: its code points, and the bound."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``RationalFormat`` raises in place of a text, as an
        ``IntegerFormat.WriteRefusal`` is called.
        """

        def syntax(
            self, text: str, fmt: "RationalFormat", reason: Reason, index: int, /
        ) -> Exception:
            """The text given to ``write_str`` is refused by the read's grammar."""
            ...

        def length(
            self, fmt: "RationalFormat", constraint: LengthConstraint, count: int, bound: int, /
        ) -> Exception:
            """The text would break ``constraint``: its code points, and the bound."""
            ...

    STANDARD: ClassVar["RationalFormat"]
    """The format of no option, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write, holding nothing of the text or the value."""

    _READS = ("syntax", "length")
    _WRITES = ("syntax", "length")

    __slots__ = ()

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
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        self._start(
            {
                "allow_plus_sign": allow_plus_sign,
                "allow_leading_point": allow_leading_point,
                "allow_separators": allow_separators,
                "allow_radix_prefixes": allow_radix_prefixes,
                "allow_special_values": allow_special_values,
                "allow_leading_zeros": allow_leading_zeros,
                "refuse_exponent": refuse_exponent,
                "max_integer_digits": max_integer_digits,
                "max_decimal_integer_digits": max_decimal_integer_digits,
                "max_fraction_digits": max_fraction_digits,
                "min_length": min_length,
                "max_length": max_length,
            },
            read_refusal,
            write_refusal,
        )

    # The reads.

    def read(self, text: str, /, pos: int = 0, endpos: int = END) -> Fraction:
        """
        The fraction that the text, or the range of it, is, which ``Fraction`` holds in lowest
        terms.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``NumberSyntaxError`` or a ``NumberConstraintError``.
            TypeError: if the text is no ``str``, or an index is no ``int``.
        """
        numerator, denominator = self._answer(self._judged, text, pos, endpos)
        return Fraction(numerator, denominator)

    def try_read(self, text: str, /, pos: int = 0, endpos: int = END) -> Fraction | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        terms = self._quiet(self._judged, text, pos, endpos)
        return None if terms is None else Fraction(*terms)

    def read_value(
        self, text: str, value: Callable[[int, int], T], /, pos: int = 0, endpos: int = END
    ) -> T:
        """
        What ``value`` makes of the two terms of the rational that the text, or the range of it,
        is, as they are written: the numerator signed, and the denominator above zero. It is
        called once, by position, and never for a text refused.

        Raises:
            Exception: what the format's ``read_refusal`` answers, as ``read`` does.
            TypeError: if ``value`` answers None, which no read answers, or is no function.
        """
        checked_value(value)
        return made(value(*self._answer(self._judged, text, pos, endpos)))

    def try_read_value(
        self, text: str, value: Callable[[int, int], T], /, pos: int = 0, endpos: int = END
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        checked_value(value)
        terms = self._quiet(self._judged, text, pos, endpos)
        return None if terms is None else made(value(*terms))

    def read_str(self, text: str, /, pos: int = 0, endpos: int = END) -> str:
        """The text, or the range of it, as it was given, judged as ``read`` judges it."""
        return self._as_given(self._judged, text, pos, endpos)

    def try_read_str(self, text: str, /, pos: int = 0, endpos: int = END) -> str | None:
        """As ``read_str``, with None in place of a refusal."""
        return self._quiet_as_given(self._judged, text, pos, endpos)

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = END) -> bool:
        """Whether ``read`` would answer, and not refuse, the text or the range of it."""
        start, end = span(text, pos, endpos)
        return not isinstance(self._judged_form(text, start, end), Fault)

    # The writes.

    def write(self, value: Fraction, /) -> str:
        """
        The text of the terms the fraction holds: the numerator, with ``-`` before a negative one,
        ``/`` and the denominator.

        Raises:
            Exception: what the format's ``write_refusal`` answers, where the text would break a
                length.
            TypeError: if the value is no ``Fraction``.
        """
        return self._written(self._spelt(*_terms(value)), self._judged)

    def is_writable(self, value: Fraction, /) -> bool:
        """Whether ``write`` writes the fraction, and does not refuse it. A wrong type raises."""
        return self._writable(self._spelt(*_terms(value)), self._judged)

    def write_value(self, numerator: int, denominator: int, /) -> str:
        """
        The text of the two terms, as they are given and not reduced: ``write_value(6, 4)`` is
        ``6/4``. They are the terms ``read_value`` hands ``value``, so that a caller's own type is
        written as it is read.

        Raises:
            Exception: what the format's ``write_refusal`` answers, as ``write`` does.
            TypeError: if a term is no ``int``, which a ``bool`` is not.
            ValueError: if the denominator is not above zero.
        """
        terms = _given_terms(numerator, denominator)
        if terms is None:
            raise ValueError("the denominator of a rational is above zero")
        return self._written(self._spelt(*terms), self._judged)

    def is_writable_value(self, numerator: int, denominator: int, /) -> bool:
        """
        Whether ``write_value`` writes the terms: false too where the denominator is not above
        zero, for which it raises a ``ValueError`` of its own. A wrong type raises.
        """
        terms = _given_terms(numerator, denominator)
        return terms is not None and self._writable(self._spelt(*terms), self._judged)

    def write_str(self, text: str, /) -> str:
        """The text as it is given, a plain ``str``, where ``read_str`` reads it."""
        return self._written_str(text, self._judged_form)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of it."""
        return self._writable_str(text, self._judged_form)

    def _spelt(self, numerator: int, denominator: int) -> str | int:
        return spell_rational(numerator, denominator, self._grammar.max_length)

    # The judgement.

    def _judged_form(self, text: str, start: int, end: int) -> object:
        return self._grammar._judge_rational(text, start, end)

    def _judged(self, text: str, start: int, end: int) -> tuple[int, int] | Fault:
        found = self._grammar._judge_rational(text, start, end)
        if isinstance(found, Fault):
            return found
        numerator = digits_to_int(unseparated(found["numerator"]))
        denominator = digits_to_int(unseparated(found["denominator"]))
        return signed(found["sign"], numerator), denominator

    # What makes two alike.

    def _own(self) -> dict[str, Any]:
        return {}

    def _key(self) -> tuple[object, ...]:
        return ()


def _terms(value: object) -> tuple[int, int]:
    if not is_a(value, Fraction):
        raise TypeError(f"the value must be a Fraction, not {type(value).__name__}")
    return int.__index__(_NUMERATOR(value)), int.__index__(_DENOMINATOR(value))


def _given_terms(numerator: object, denominator: object) -> tuple[int, int] | None:
    for name, term in (("numerator", numerator), ("denominator", denominator)):
        if not is_a(term, int) or is_a(term, bool):
            raise TypeError(f"the {name} must be an int, not {type(term).__name__}")
    plain = int.__index__(denominator)  # type: ignore[arg-type]
    if plain <= 0:
        return None
    return int.__index__(numerator), plain  # type: ignore[arg-type]
