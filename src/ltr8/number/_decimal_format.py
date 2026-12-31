"""The format of a decimal: the read of a ``number`` to a ``Decimal``, and the write of one."""

from decimal import Decimal
from typing import Any, ClassVar, Protocol, final

from ._base import END, Format
from ._bounds import Bounds, IntegerSize, bound_options, held_size
from ._errors import Constraint, LengthConstraint, Limit, Reason
from ._fault import Fault, syntax_fault
from ._grammar import DEFAULT_MAX_LENGTH
from ._kind import is_a
from ._spell import Spelt, decimal_parts, spell_decimal
from ._values import decimal, exact, is_special


@final
class DecimalFormat(Format):
    """
    Reads a ``number`` to its exact ``Decimal`` and writes one back, under one set of options.
    With none it reads RFC 8259's ``number``. It is immutable, holds nothing of a read, and may be
    shared between threads as freely as the refusals it is made with; the library's may.

    A read keeps the digits as written: ``1.50`` is ``Decimal('1.50')``, ``1e3`` is
    ``Decimal('1E+3')``, and an integer of any radix has exponent 0. A zero has no sign, no power
    of ten above 0, and none below -6,176. The read judges the length, the form, a special value,
    which it refuses ``SPECIAL_VALUE``, then the limit ``EXPONENT``: the power of ten of a value's
    leading digit is -6,176 to 6,144, decimal128's, judged before the value is built. Then the
    bounds and the step judge the exact value. No ``decimal`` context of the caller's changes an
    answer: the library does no arithmetic and no comparison of a ``Decimal``.

    A write answers the General Decimal Arithmetic's scientific string, with a lowercase ``e`` and
    a sign on every exponent: ``Decimal('1E+3')`` is ``1e+3``, ``Decimal('1.50')`` is ``1.50``.
    Its scale is kept, so the text reads back to the same digits and exponent, but of a zero no
    read gives: a zero of a power of ten above 0 is written ``0``, one below -6,176 ``0e-6176``,
    and a negative zero has no sign. Under ``refuse_exponent`` every value is written with no
    exponent, and ``Decimal('1E+3')`` is ``1000``. A NaN, a signalling one among them, is written
    ``.nan`` and an infinity ``.inf`` or ``-.inf``, which every read refuses: without
    ``allow_special_values`` as ``NAN`` or ``INFINITY``, and with it as ``SPECIAL_VALUE``. The
    write judges its text as ``read`` would, and refuses it with the read's refusal.

    Args:
        allow_plus_sign, allow_leading_point, allow_separators, allow_radix_prefixes,
        allow_special_values, allow_leading_zeros, refuse_exponent, max_integer_digits,
        max_decimal_integer_digits, max_fraction_digits, min_length, max_length: The grammar,
            as ``NumberGrammar`` takes them.
        size: An ``IntegerSize``, which a decimal takes and reads as with none; a bound outside it
            makes no format.
        min, exclusive_min, max, exclusive_max, multiple_of: The bounds and the step, as
            ``IntegerFormat`` takes them.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: as ``IntegerFormat``.
        ValueError: as ``IntegerFormat``.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``DecimalFormat`` raises in place of a decimal, as an
        ``IntegerFormat.ReadRefusal`` is called: by position, only where a read refuses, handed
        the very text, the range read, the format and why.
        """

        def syntax(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "DecimalFormat",
            reason: Reason,
            index: int,
            /,
        ) -> Exception:
            """The range is no decimal of the format: why, and where, into ``text``."""
            ...

        def length(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "DecimalFormat",
            constraint: LengthConstraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The range's length breaks ``constraint``: its code points, and the bound."""
            ...

        def bound(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "DecimalFormat",
            constraint: Constraint,
            bound: int | Decimal,
            /,
        ) -> Exception:
            """The value breaks a bound or the step, handed as the format holds it."""
            ...

        def limit(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "DecimalFormat",
            limit: Limit,
            bound: int,
            index: int | None,
            /,
        ) -> Exception:
            """The value's exponent is past decimal128's: ``EXPONENT``, the end it is past,
            -6,176 or 6,144, and the index, None, since the limit names no place in the text."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``DecimalFormat`` raises in place of a text, as an
        ``IntegerFormat.WriteRefusal`` is called.
        """

        def syntax(
            self, text: str, fmt: "DecimalFormat", reason: Reason, index: int, /
        ) -> Exception:
            """The text is refused by the read's grammar: a run past a bound on digits, or a
            special value."""
            ...

        def length(
            self, fmt: "DecimalFormat", constraint: LengthConstraint, count: int, bound: int, /
        ) -> Exception:
            """The text would break ``constraint``: its code points, and the bound."""
            ...

        def bound(
            self, text: str, fmt: "DecimalFormat", constraint: Constraint, bound: int | Decimal, /
        ) -> Exception:
            """The value breaks a bound or the step."""
            ...

        def limit(
            self, text: str, fmt: "DecimalFormat", limit: Limit, bound: int, index: int | None, /
        ) -> Exception:
            """The value's exponent is past decimal128's: ``EXPONENT``, the end it is past, and
            the index, None, since the limit names no place in the text."""
            ...

    STANDARD: ClassVar["DecimalFormat"]
    """The format of no option: RFC 8259's numbers, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write, holding nothing of the text or the value."""

    _READS = ("syntax", "length", "bound", "limit")
    _WRITES = ("syntax", "length", "bound", "limit")

    __slots__ = ("_bounds", "_size")

    _bounds: Bounds | None
    _size: IntegerSize | None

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
        size: IntegerSize | None = None,
        min: int | Decimal | None = None,
        exclusive_min: int | Decimal | None = None,
        max: int | Decimal | None = None,
        exclusive_max: int | Decimal | None = None,
        multiple_of: int | Decimal | None = None,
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
        held = held_size(size)
        options = bound_options(min, exclusive_min, max, exclusive_max, multiple_of)
        setting = object.__setattr__
        setting(self, "_size", held)
        setting(
            self,
            "_bounds",
            Bounds(options, held, None) if any(v is not None for v in options.values()) else None,
        )

    # The options.

    @property
    def size(self) -> IntegerSize | None:
        return self._size

    @property
    def min(self) -> int | Decimal | None:
        return _option(self._bounds, "min")

    @property
    def exclusive_min(self) -> int | Decimal | None:
        return _option(self._bounds, "exclusive_min")

    @property
    def max(self) -> int | Decimal | None:
        return _option(self._bounds, "max")

    @property
    def exclusive_max(self) -> int | Decimal | None:
        return _option(self._bounds, "exclusive_max")

    @property
    def multiple_of(self) -> int | Decimal | None:
        return _option(self._bounds, "multiple_of")

    # The reads.

    def read(self, text: str, /, pos: int = 0, endpos: int = END) -> Decimal:
        """
        The exact decimal that the text, or the range of it, is, its digits as written.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``NumberSyntaxError``, a ``NumberConstraintError`` or a ``NumberLimitError``.
            TypeError: if the text is no ``str``, or ``pos`` or ``endpos`` is no index the host
                takes, by ``operator.index``: an ``int``, a ``bool`` among them, or an object of
                ``__index__``.
        """
        result: Decimal = self._answer(self._judged, text, pos, endpos)
        return result

    def try_read(self, text: str, /, pos: int = 0, endpos: int = END) -> Decimal | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        result: Decimal | None = self._quiet(self._judged, text, pos, endpos)
        return result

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

    def write(self, value: Decimal, /) -> str:
        """
        The text of the decimal, which ``read`` reads back to the same digits and exponent, but of
        a zero no read gives, which it reads back to the same number.

        Raises:
            Exception: what the format's ``write_refusal`` answers where ``read`` would refuse the
                text: for its length, a run past a bound on digits, a special value, the limit
                ``EXPONENT``, a bound or the step.
            TypeError: if the value is no ``Decimal``.
        """
        return self._written(self._spelt(value), self._judged)

    def is_writable(self, value: Decimal, /) -> bool:
        """Whether ``write`` writes the decimal, and does not refuse it. A wrong type raises."""
        return self._writable(self._spelt(value), self._judged)

    def write_str(self, text: str, /) -> str:
        """The text as it is given, a plain ``str``, where ``read_str`` reads it."""
        return self._written_str(text, self._judged)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of it."""
        return self._writable_str(text, self._judged)

    def _spelt(self, value: object) -> Spelt:
        if not is_a(value, Decimal):
            raise TypeError(f"the value must be a Decimal, not {type(value).__name__}")
        parts = decimal_parts(value)
        if isinstance(parts, str):
            return parts
        grammar = self._grammar
        return spell_decimal(parts, grammar.refuse_exponent, grammar.max_length)

    # The judgement.

    def _judged(self, text: str, start: int, end: int) -> Decimal | Fault:
        found = self._grammar._judge_number(text, start, end)
        if isinstance(found, Fault):
            return found
        if is_special(found):
            return syntax_fault("SPECIAL_VALUE", start)
        value = decimal(found)
        if isinstance(value, Fault) or self._bounds is None:
            return value
        broken = self._bounds.judge(exact(found))
        return value if broken is None else broken

    # What makes two alike.

    def _own(self) -> dict[str, Any]:
        own: dict[str, Any] = {}
        if self._size is not None:
            own["size"] = self._size
        if self._bounds is not None:
            own.update(self._bounds.given())
        return own

    def _key(self) -> tuple[object, ...]:
        bounds = None if self._bounds is None else self._bounds.settings()
        return self._size, bounds


def _option(bounds: Bounds | None, name: str) -> int | Decimal | None:
    return None if bounds is None else bounds.given().get(name)
