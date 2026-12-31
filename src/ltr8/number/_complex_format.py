"""The format of a complex number: the read of one to two exact parts, and the write of one."""

from collections.abc import Callable
from decimal import Decimal
from typing import Any, ClassVar, Protocol, final

from ._base import END, Format, T, checked_value, made
from ._errors import LengthConstraint, Limit, Reason
from ._fault import Fault
from ._forms import Complex, complex_of
from ._grammar import DEFAULT_MAX_LENGTH
from ._kind import is_a
from ._spell import DecimalParts, Spelt, decimal_length, decimal_parts, decimal_text, spell_complex

# The parts of a ``Complex``, by the class's own slots: a subclass's properties are its own, and
# are never called.
_REAL = Complex.__dict__["real"]
_IMAG = Complex.__dict__["imag"]


@final
class ComplexFormat(Format):
    """
    Reads a ``complex``, such as ``3-4.5i``, ``2j`` or ``42``, to its two exact parts, and writes
    one back, under one set of options. It is immutable, holds nothing of a read, and may be shared
    between threads as freely as the refusals it is made with; the library's may.

    A read answers a ``Complex`` of two ``Decimal`` parts, each as ``DecimalFormat`` reads it, and
    0 of a part not written: a real part alone, ``42``, is a complex number whose imaginary part is
    zero. Python's ``complex`` is of two binary64 floats, and rounds, so it is neither read nor
    written. A complex number holds no bound, no step and no size, and the bounds on digits hold
    none. A read judges the length, the form, then the limit ``EXPONENT`` of each part, the real
    part first: no part is rounded, left out or made a zero.

    A write answers both parts always: the real part as ``DecimalFormat`` writes it, the sign of
    the imaginary part, its magnitude, and ``i``. So ``Complex(Decimal(42), Decimal(0))`` is
    ``42+0i``, and a part's zero has no sign. Under ``refuse_exponent`` each part is written with no
    exponent. The write judges its text as ``read`` would, and refuses it with the read's refusal.

    Args:
        allow_plus_sign, allow_leading_point, allow_separators, allow_radix_prefixes,
        allow_special_values, allow_leading_zeros, refuse_exponent, max_integer_digits,
        max_decimal_integer_digits, max_fraction_digits, min_length, max_length: The grammar,
            as ``NumberGrammar`` takes them. ``allow_special_values`` changes only the reason a
            special value whole is refused for.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if an option is of the wrong type, or a refusal lacks a method it must have.
        ValueError: if a figure is out of its range.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``ComplexFormat`` raises in place of a complex number, as an
        ``IntegerFormat.ReadRefusal`` is called.
        """

        def syntax(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "ComplexFormat",
            reason: Reason,
            index: int,
            /,
        ) -> Exception:
            """The range is no complex number: why, and where, into ``text``."""
            ...

        def length(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "ComplexFormat",
            constraint: LengthConstraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The range's length breaks ``constraint``: its code points, and the bound."""
            ...

        def limit(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "ComplexFormat",
            limit: Limit,
            bound: int,
            index: int | None,
            /,
        ) -> Exception:
            """A part's exponent is past decimal128's: ``EXPONENT``, the end it is past, and the
            index, None, since the limit names no place in the text."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``ComplexFormat`` raises in place of a text, as an
        ``IntegerFormat.WriteRefusal`` is called.
        """

        def syntax(
            self, text: str, fmt: "ComplexFormat", reason: Reason, index: int, /
        ) -> Exception:
            """The text is refused by the read's grammar: of a value, a part that is a NaN or an
            infinity, which no complex number's text holds."""
            ...

        def length(
            self, fmt: "ComplexFormat", constraint: LengthConstraint, count: int, bound: int, /
        ) -> Exception:
            """The text would break ``constraint``: its code points, and the bound."""
            ...

        def limit(
            self, text: str, fmt: "ComplexFormat", limit: Limit, bound: int, index: int | None, /
        ) -> Exception:
            """A part's exponent is past decimal128's: ``EXPONENT``, the end it is past, and the
            index, None, since the limit names no place in the text."""
            ...

    STANDARD: ClassVar["ComplexFormat"]
    """The format of no option, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write, holding nothing of the text or the value."""

    _READS = ("syntax", "length", "limit")
    _WRITES = ("syntax", "length", "limit")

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

    def read(self, text: str, /, pos: int = 0, endpos: int = END) -> Complex:
        """
        The complex number that the text, or the range of it, is.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``NumberSyntaxError``, a ``NumberConstraintError`` or a ``NumberLimitError``.
            TypeError: if the text is no ``str``, or ``pos`` or ``endpos`` is no index the host
                takes, by ``operator.index``: an ``int``, a ``bool`` among them, or an object of
                ``__index__``.
        """
        result: Complex = self._answer(self._judged, text, pos, endpos)
        return result

    def try_read(self, text: str, /, pos: int = 0, endpos: int = END) -> Complex | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        result: Complex | None = self._quiet(self._judged, text, pos, endpos)
        return result

    def read_value(
        self,
        text: str,
        value: Callable[[Decimal, Decimal], T],
        /,
        pos: int = 0,
        endpos: int = END,
    ) -> T:
        """
        What ``value`` makes of the two parts of the complex number that the text, or the range of
        it, is: the real part, then the imaginary part, each a ``Decimal`` as ``read`` gives it. It
        is called once, by position, and never for a text refused.

        Raises:
            Exception: what the format's ``read_refusal`` answers, as ``read`` does.
            TypeError: if ``value`` answers None, which no read answers, or is no function.
        """
        checked_value(value)
        found: Complex = self._answer(self._judged, text, pos, endpos)
        return made(value(found.real, found.imag))

    def try_read_value(
        self,
        text: str,
        value: Callable[[Decimal, Decimal], T],
        /,
        pos: int = 0,
        endpos: int = END,
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        checked_value(value)
        found: Complex | None = self._quiet(self._judged, text, pos, endpos)
        return None if found is None else made(value(found.real, found.imag))

    def read_str(self, text: str, /, pos: int = 0, endpos: int = END) -> str:
        """The text, or the range of it, as it was given, judged as ``read`` judges it."""
        return self._as_given(self._judged, text, pos, endpos)

    def try_read_str(self, text: str, /, pos: int = 0, endpos: int = END) -> str | None:
        """As ``read_str``, with None in place of a refusal."""
        return self._quiet_as_given(self._judged, text, pos, endpos)

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = END) -> bool:
        """Whether ``read`` would answer, and not refuse, the text or the range of it."""
        return self._valid(self._judged, text, pos, endpos)

    # The writes.

    def write(self, value: Complex, /) -> str:
        """
        The text of both parts of the complex number, which ``read`` reads back to the same two
        parts, each as ``DecimalFormat`` reads back what it writes.

        Raises:
            Exception: what the format's ``write_refusal`` answers where ``read`` would refuse the
                text: for its length, a part that is a NaN or an infinity, or the limit
                ``EXPONENT``.
            TypeError: if the value is no ``Complex``, or a part no ``Decimal``.
        """
        if not is_a(value, Complex):
            raise TypeError(f"the value must be a Complex, not {type(value).__name__}")
        return self._written(self._spelt(_REAL.__get__(value), _IMAG.__get__(value)), self._judged)

    def is_writable(self, value: Complex, /) -> bool:
        """Whether ``write`` writes the complex number, and does not refuse it."""
        if not is_a(value, Complex):
            raise TypeError(f"the value must be a Complex, not {type(value).__name__}")
        spelt = self._spelt(_REAL.__get__(value), _IMAG.__get__(value))
        return self._writable(spelt, self._judged)

    def write_value(self, real: Decimal, imag: Decimal, /) -> str:
        """The text of the two parts, as ``write`` writes the ``Complex`` of them."""
        return self._written(self._spelt(real, imag), self._judged)

    def is_writable_value(self, real: Decimal, imag: Decimal, /) -> bool:
        """Whether ``write_value`` writes the two parts, and does not refuse them."""
        return self._writable(self._spelt(real, imag), self._judged)

    def write_str(self, text: str, /) -> str:
        """The text as it is given, a plain ``str``, where ``read_str`` reads it."""
        return self._written_str(text, self._judged)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of it."""
        return self._writable_str(text, self._judged)

    def _spelt(self, real: object, imag: object) -> Spelt:
        for name, part in (("real", real), ("imag", imag)):
            if not is_a(part, Decimal):
                raise TypeError(f"the {name} part must be a Decimal, not {type(part).__name__}")
        first = decimal_parts(real)  # type: ignore[arg-type]
        second = decimal_parts(imag)  # type: ignore[arg-type]
        grammar = self._grammar
        plain = grammar.refuse_exponent
        if isinstance(first, str) or isinstance(second, str):
            # A NaN or an infinity, which the text of no complex number holds: the text is
            # spelt, and the read refuses it.
            return _special_part(first, second, plain, grammar.max_length)
        return spell_complex(first, second, plain, grammar.max_length)

    # The judgement.

    def _judged(self, text: str, start: int, end: int) -> Complex | Fault:
        found = self._grammar._judge_complex(text, start, end)
        if isinstance(found, Fault):
            return found
        sign, first, second_sign, second, unit = found.groups()
        if second is not None:
            return complex_of(sign, first, second_sign, second)
        if unit is not None:
            return complex_of(None, None, sign, first)
        return complex_of(sign, first, None, None)

    # What makes two alike.

    def _own(self) -> dict[str, Any]:
        return {}

    def _key(self) -> tuple[object, ...]:
        return ()


def _special_part(
    real: DecimalParts | str, imag: DecimalParts | str, plain: bool, longest: int
) -> Spelt:
    """The text of two parts of which one at least is a NaN or an infinity, or its length."""
    if isinstance(imag, str):
        sign, magnitude = ("-", imag[1:]) if imag[0] == "-" else ("+", imag)
        imag_length = len(magnitude)
    else:
        sign = "-" if imag[0] else "+"
        unsigned = (False, imag[1], imag[2])
        imag_length = decimal_length(unsigned, plain)
    real_length = len(real) if isinstance(real, str) else decimal_length(real, plain)
    count = real_length + 1 + imag_length + 1
    if count > longest:
        return count
    left = real if isinstance(real, str) else decimal_text(real, plain)
    right = magnitude if isinstance(imag, str) else decimal_text(unsigned, plain)
    return f"{left}{sign}{right}i"
