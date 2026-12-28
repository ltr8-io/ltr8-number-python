"""The format of an integer: the reads of a ``number`` to an ``int``, and the write of one."""

from decimal import Decimal
from typing import Any, ClassVar, NamedTuple, Protocol, final

from ._base import END, Format
from ._bounds import Bounds, IntegerSize, bound_options, held_size, size_digits
from ._errors import Constraint, LengthConstraint, Limit, Reason
from ._exact import digits_to_int
from ._fault import Fault, syntax_fault
from ._forms import signed, unseparated
from ._grammar import DEFAULT_MAX_LENGTH, check_switch
from ._kind import is_a
from ._spell import spell_integer
from ._values import based, decimal_point, integral, is_decimal, is_special


class _Range(NamedTuple):
    least: int
    greatest: int
    digits: int


_INT64 = _Range(-(2**63), 2**63 - 1, 19)
_UINT64 = _Range(0, 2**64 - 1, 20)


@final
class IntegerFormat(Format):
    """
    Reads a ``number`` to an ``int`` and writes one back, under one set of options. With none it
    reads RFC 8259's ``number`` that is an integer, of any size, and writes RFC 8259's ``int``. It
    is immutable, holds nothing of a read, and may be shared between threads as freely as the
    refusals it is made with; the library's may.

    A read judges the text's length, then its form, then a decimal or a special value where an
    integer is read, then the size, then the digits of the value, then the bounds and the step,
    which judge the exact value. ``read`` answers an integer of any size; ``read_int64`` and
    ``read_uint64`` refuse one past a signed or an unsigned integer of 64 bits as the limit
    ``RANGE``. A refused read raises what the format's ``read_refusal`` answers; a read whose name
    begins ``try_`` answers None in its place, and ``is_valid`` a ``bool``, and neither calls a
    refusal or makes an exception.

    A write answers RFC 8259's ``int``: a ``-`` before a negative integer, then its digits, ``0``
    for zero, and no switch's spelling. It judges that text as ``read`` would judge it, and refuses
    it with the read's refusal, which the format's ``write_refusal`` answers. ``write_str``
    answers a text as it is given, where ``read_str`` reads it.

    Args:
        allow_plus_sign, allow_leading_point, allow_separators, allow_radix_prefixes,
        allow_special_values, allow_leading_zeros, refuse_exponent, max_integer_digits,
        max_decimal_integer_digits, max_fraction_digits, min_length, max_length: The grammar,
            as ``NumberGrammar`` takes them.
        allow_integral_decimals: Reads a decimal whose value is an integer, ``1.0`` or ``1e3``.
            Without it every decimal is refused ``DECIMAL``.
        size: An ``IntegerSize`` that every value read is within, or None for any.
        min, exclusive_min, max, exclusive_max: The bounds on the value, each an ``int`` or a
            ``Decimal``, and of each side one or none.
        multiple_of: A value above 0 that every value read is an integer multiple of.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if an option is of the wrong type, a ``float`` bound among them, or a refusal
            lacks a method it must have.
        ValueError: if a figure is out of its range, or the options admit no value: a bound of
            more than 1,024 digits or an exponent past 8,192, two bounds of a side, a step not
            above 0, a bound outside the size, or bounds that leave no value or no multiple of the
            step between them.
    """

    class ReadRefusal(Protocol):
        """
        What a read of an ``IntegerFormat`` raises in place of an integer: each method answers the
        exception, and the format raises it. It is called by position and only where a read
        refuses, never by a quiet read or ``is_valid``, and handed the very text the read was
        given, the range read, the format, then why. Nothing handed is to be kept past the call.
        """

        def syntax(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "IntegerFormat",
            reason: Reason,
            index: int,
            /,
        ) -> Exception:
            """The range is no integer of the format: why, and where, into ``text``."""
            ...

        def length(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "IntegerFormat",
            constraint: LengthConstraint,
            count: int | None,
            bound: int,
            /,
        ) -> Exception:
            """The range's length breaks ``constraint``: its code points, and the bound. ``count``
            is None where the text is within ``max_length`` and the value's digits written out
            broke it."""
            ...

        def size(
            self, text: str, pos: int, endpos: int, fmt: "IntegerFormat", size: IntegerSize, /
        ) -> Exception:
            """The value is outside the format's size."""
            ...

        def bound(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "IntegerFormat",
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
            fmt: "IntegerFormat",
            limit: Limit,
            bound: int,
            index: int,
            /,
        ) -> Exception:
            """The value is past the range of ``read_int64`` or ``read_uint64``: ``RANGE``, the
            end of the range it is past, and the number's first character."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of an ``IntegerFormat`` raises in place of a text: each method answers the
        exception, called by position and only where a write refuses, never by a check. Each is
        handed the text the write was given or would have written, never the value, but
        ``length``, which is handed the count of its code points.
        """

        def syntax(
            self, text: str, fmt: "IntegerFormat", reason: Reason, index: int, /
        ) -> Exception:
            """The text is refused by the read's grammar: of a value, a run of digits past
            ``max_integer_digits``, ``CHARACTER``."""
            ...

        def length(
            self, fmt: "IntegerFormat", constraint: LengthConstraint, count: int, bound: int, /
        ) -> Exception:
            """The text would break ``constraint``: its code points, and the bound."""
            ...

        def size(self, text: str, fmt: "IntegerFormat", size: IntegerSize, /) -> Exception:
            """The value is outside the format's size."""
            ...

        def bound(
            self, text: str, fmt: "IntegerFormat", constraint: Constraint, bound: int | Decimal, /
        ) -> Exception:
            """The value breaks a bound or the step."""
            ...

    STANDARD: ClassVar["IntegerFormat"]
    """The format of no option: RFC 8259's integers, of any size, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read: a ``NumberSyntaxError``, a ``NumberConstraintError`` or a
    ``NumberLimitError``, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write, holding nothing of the text or the value."""

    _READS = ("syntax", "length", "size", "bound", "limit")
    _WRITES = ("syntax", "length", "size", "bound")

    __slots__ = ("_bounds", "_integral", "_size")

    _bounds: Bounds | None
    _integral: bool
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
        allow_integral_decimals: bool = False,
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
        setting(self, "_integral", check_switch("allow_integral_decimals", allow_integral_decimals))
        setting(self, "_size", held)
        setting(
            self,
            "_bounds",
            Bounds(options, held, None) if any(v is not None for v in options.values()) else None,
        )

    # The options.

    @property
    def allow_integral_decimals(self) -> bool:
        return self._integral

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

    def read(self, text: str, /, pos: int = 0, endpos: int = END) -> int:
        """
        The integer that the text, or the range of it, is, of any size.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``NumberSyntaxError`` or a ``NumberConstraintError``.
            TypeError: if the text is no ``str``, or ``pos`` or ``endpos`` is no index the host
                takes, by ``operator.index``: an ``int``, a ``bool`` among them, or an object of
                ``__index__``.
        """
        result: int = self._answer(self._judged, text, pos, endpos)
        return result

    def try_read(self, text: str, /, pos: int = 0, endpos: int = END) -> int | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        result: int | None = self._quiet(self._judged, text, pos, endpos)
        return result

    def read_int64(self, text: str, /, pos: int = 0, endpos: int = END) -> int:
        """
        As ``read``, of an integer that a signed integer of 64 bits holds, -2**63 to 2**63 - 1: one
        past it is refused as the limit ``RANGE``, the end it is past its figure, at the number's
        first character.
        """
        result: int = self._answer(self._int64, text, pos, endpos)
        return result

    def try_read_int64(self, text: str, /, pos: int = 0, endpos: int = END) -> int | None:
        """As ``read_int64``, with None in place of a refusal."""
        result: int | None = self._quiet(self._int64, text, pos, endpos)
        return result

    def read_uint64(self, text: str, /, pos: int = 0, endpos: int = END) -> int:
        """
        As ``read``, of an integer that an unsigned integer of 64 bits holds, 0 to 2**64 - 1: one
        past either end is refused as the limit ``RANGE``, as ``read_int64`` refuses. ``-0`` is 0.
        """
        result: int = self._answer(self._uint64, text, pos, endpos)
        return result

    def try_read_uint64(self, text: str, /, pos: int = 0, endpos: int = END) -> int | None:
        """As ``read_uint64``, with None in place of a refusal."""
        result: int | None = self._quiet(self._uint64, text, pos, endpos)
        return result

    def read_str(self, text: str, /, pos: int = 0, endpos: int = END) -> str:
        """The text, or the range of it, as it was given, judged as ``read`` judges it."""
        result: str = self._as_given(self._judged, text, pos, endpos)
        return result

    def try_read_str(self, text: str, /, pos: int = 0, endpos: int = END) -> str | None:
        """As ``read_str``, with None in place of a refusal."""
        result: str | None = self._quiet_as_given(self._judged, text, pos, endpos)
        return result

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = END) -> bool:
        """Whether ``read`` would answer, and not refuse, the text or the range of it."""
        result: bool = self._valid(self._judged, text, pos, endpos)
        return result

    # The writes.

    def write(self, value: int, /) -> str:
        """
        RFC 8259's ``int`` of the integer, which ``read`` reads back to the same integer.

        Raises:
            Exception: what the format's ``write_refusal`` answers where ``read`` would refuse
                the text: for its length, a run past ``max_integer_digits``, the size, a bound or
                the step.
            TypeError: if the value is no ``int``, which a ``bool`` is not.
        """
        return self._written(spell_integer(_plain(value), self._grammar.max_length), self._judged)

    def is_writable(self, value: int, /) -> bool:
        """Whether ``write`` writes the integer, and does not refuse it. A wrong type raises."""
        # A check needs only whether the text is past the length, which a refusal would count.
        spelt = spell_integer(_plain(value), self._grammar.max_length, counted=False)
        return self._writable(spelt, self._judged)

    def write_str(self, text: str, /) -> str:
        """The text as it is given, a plain ``str``, where ``read_str`` reads it."""
        return self._written_str(text, self._judged)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of it."""
        return self._writable_str(text, self._judged)

    # The judgement.

    def _judged(self, text: str, start: int, end: int) -> int | Fault:
        return self._integer(text, start, end, None)

    def _int64(self, text: str, start: int, end: int) -> int | Fault:
        return self._integer(text, start, end, _INT64)

    def _uint64(self, text: str, start: int, end: int) -> int | Fault:
        return self._integer(text, start, end, _UINT64)

    def _integer(  # noqa: PLR0911, PLR0912 -- the order the hub gives a typed read
        self, text: str, start: int, end: int, held: _Range | None
    ) -> int | Fault:
        grammar = self._grammar
        found = grammar._judge_number(text, start, end)
        if isinstance(found, Fault):
            return found
        size = self._size
        digits: int | None = None
        if not is_decimal(found):
            if is_special(found):
                return syntax_fault("SPECIAL_VALUE", start)
            value = signed(found["sign"], based(found))
        elif found["fraction"] is None and found["exponent"] is None:
            value = signed(found["sign"], digits_to_int(unseparated(found["integer"])))
        else:
            whole = integral(found) if self._integral else None
            if whole is None:
                return decimal_point(found)
            negative, written, zeros = whole
            digits = len(written) + zeros if written else 0
            if size is not None:
                if digits > size_digits(size):
                    return Fault("SIZE", "SIZE", None, None, size)
            elif held is not None:
                if digits > held.digits:
                    return _range(negative, held, start)
            elif digits > grammar.max_length:
                return Fault("LENGTH", "MAX_LENGTH", None, None, grammar.max_length)
            magnitude = digits_to_int(written + "0" * zeros) if written else 0
            value = -magnitude if negative else magnitude
        if size is not None and not size.least <= value <= size.greatest:
            return Fault("SIZE", "SIZE", None, None, size)
        if held is not None:
            if not held.least <= value <= held.greatest:
                return _range(value < 0, held, start)
        elif digits is not None and digits > grammar.max_length:
            return Fault("LENGTH", "MAX_LENGTH", None, None, grammar.max_length)
        if self._bounds is not None:
            broken = self._bounds.judge((value, 0, 0))
            if broken is not None:
                return broken
        return value

    # What makes two alike.

    def _own(self) -> dict[str, Any]:
        own: dict[str, Any] = {}
        if self._integral:
            own["allow_integral_decimals"] = True
        if self._size is not None:
            own["size"] = self._size
        if self._bounds is not None:
            own.update(self._bounds.given())
        return own

    def _key(self) -> tuple[object, ...]:
        bounds = None if self._bounds is None else self._bounds.settings()
        return self._integral, self._size, bounds


def _range(negative: bool, held: _Range, start: int) -> Fault:
    return Fault("LIMIT", "RANGE", start, None, held.least if negative else held.greatest)


def _plain(value: object) -> int:
    if not is_a(value, int) or is_a(value, bool):
        raise TypeError(f"the value must be an int, not {type(value).__name__}")
    return int.__index__(value)


def _option(bounds: Bounds | None, name: str) -> int | Decimal | None:
    return None if bounds is None else bounds.given().get(name)
