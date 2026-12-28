"""The format of a float: the reads of a ``number`` and a ``hex-float``, and the write of one."""

import math
from decimal import Decimal
from typing import Any, ClassVar, Literal, Protocol, TypeAlias, final, get_args

from ._base import END, Format
from ._bounds import Bounds, IntegerSize, bound_options, held_size
from ._errors import Constraint, LengthConstraint, Reason, TextReason
from ._exact import BINARY32, BINARY64, Binary, is_binary32
from ._fault import Fault, syntax_fault
from ._grammar import DEFAULT_MAX_LENGTH, check_switch
from ._kind import is_a
from ._spell import spell_float, spell_special
from ._values import exact, hex_exact, hex_nearest, nearest_of, special_float

Width: TypeAlias = Literal["binary64", "binary32"]
_WIDTHS: dict[str, Width] = {name: name for name in get_args(Width)}


def _width(given: object) -> Width:
    if not is_a(given, str):
        raise TypeError(f"width must be a str, not {type(given).__name__}")
    # A plain ``str``, made before it is compared: a subclass's ``__eq__`` and ``__hash__`` are
    # its own, and are never called.
    plain = str.__str__(given)
    if plain not in _WIDTHS:
        raise ValueError("width is one of binary64, binary32")
    return _WIDTHS[plain]


@final
class FloatFormat(Format):
    """
    Reads a ``number`` to the nearest ``float`` of a width and writes one back, under one set of
    options. With none it reads RFC 8259's ``number`` to the nearest IEEE 754 binary64. It is
    immutable, holds nothing of a read, and may be shared between threads as freely as the
    refusals it is made with; the library's may.

    A read rounds the text's exact value once to the nearest float of the width, ties to even: a
    binary32 is never rounded through a binary64, and is answered as the ``float`` of the same
    value. It judges the length, the form, then a NaN where a bound or the step is set, which it
    refuses ``NAN``, then the overflow, then the bounds and the step. A finite text that rounds to
    an infinity is refused for ``REFUSE_OVERFLOW`` where the read reads no infinity, which is
    without ``allow_special_values``, and where ``refuse_overflow`` is set. A bound is rounded to
    the width once, when the format is made, and judges the float; the step judges the text's
    exact value. ``read_hex_float`` reads a ``hex-float``, ``0x1.8p3``, and no ``number``; it
    reads no special value, and so no infinity, under any switch.

    A write answers the fewest digits that read back to the same float of the width, of several
    the nearest and of two the even, in ECMAScript's layout: ``1.5``, ``100``, ``1e+21``,
    ``1.23e-7``, and ``-0`` for a negative zero. A binary32's digits are its own: ``0.1``. Under
    ``refuse_exponent`` no exponent is written at any power of ten. A NaN is written ``.nan``,
    whatever its sign and payload, and the infinities ``.inf`` and ``-.inf``, which a read
    without ``allow_special_values`` refuses. The write judges its text as ``read`` would, and
    refuses it with the read's refusal. A ``float`` that no binary32 holds has no text of a
    format of ``width="binary32"``, and its write is refused through ``unwritable``, ``WIDTH``.

    Args:
        allow_plus_sign, allow_leading_point, allow_separators, allow_radix_prefixes,
        allow_special_values, allow_leading_zeros, refuse_exponent, max_integer_digits,
        max_decimal_integer_digits, max_fraction_digits, min_length, max_length: The grammar,
            as ``NumberGrammar`` takes them. The bounds on digits hold no ``hex-float``.
        width: ``"binary64"`` or ``"binary32"``, the float read and written.
        refuse_overflow: Refuses a finite text that rounds to an infinity, which a read with
            ``allow_special_values`` would otherwise read as one.
        size: An ``IntegerSize``, which a float takes and reads as with none.
        min, exclusive_min, max, exclusive_max, multiple_of: The bounds and the step, each an
            ``int`` or a ``Decimal``.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: as ``IntegerFormat``.
        ValueError: as ``IntegerFormat``, judged on the bounds rounded to the width: a bound
            that rounds to an infinity, bounds that leave no float between them, or no float that
            a multiple of the step rounds to.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``FloatFormat`` raises in place of a float, as an
        ``IntegerFormat.ReadRefusal`` is called.
        """

        def syntax(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "FloatFormat",
            reason: Reason,
            index: int,
            /,
        ) -> Exception:
            """The range is no float of the format: why, and where, into ``text``."""
            ...

        def length(  # noqa: PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "FloatFormat",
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
            fmt: "FloatFormat",
            constraint: Constraint,
            bound: float,
            /,
        ) -> Exception:
            """The float breaks a bound, handed rounded to the width as it judged the float."""
            ...

        def constraint(
            self, text: str, pos: int, endpos: int, fmt: "FloatFormat", constraint: Constraint, /
        ) -> Exception:
            """The text breaks ``REFUSE_OVERFLOW`` or its exact value ``MULTIPLE_OF``."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``FloatFormat`` raises in place of a text, as an
        ``IntegerFormat.WriteRefusal`` is called.
        """

        def syntax(self, text: str, fmt: "FloatFormat", reason: Reason, index: int, /) -> Exception:
            """The text is refused by the read's grammar: a run past a bound on digits, or a
            special value."""
            ...

        def length(
            self, fmt: "FloatFormat", constraint: LengthConstraint, count: int, bound: int, /
        ) -> Exception:
            """The text would break ``constraint``: its code points, and the bound."""
            ...

        def bound(
            self, text: str, fmt: "FloatFormat", constraint: Constraint, bound: float, /
        ) -> Exception:
            """The float breaks a bound, rounded to the width."""
            ...

        def constraint(self, text: str, fmt: "FloatFormat", constraint: Constraint, /) -> Exception:
            """The text's exact value is no multiple of the step."""
            ...

        def unwritable(self, fmt: "FloatFormat", reason: TextReason, /) -> Exception:
            """The float has no text of the format: ``WIDTH``, of a ``float`` that no binary32
            holds, given to a format of ``width="binary32"``."""
            ...

    STANDARD: ClassVar["FloatFormat"]
    """The format of no option: RFC 8259's numbers to a binary64, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write, holding nothing of the text or the value. Of
    ``unwritable`` it is a ``NumberTextError``."""

    _READS = ("syntax", "length", "bound", "constraint")
    _WRITES = ("syntax", "length", "bound", "constraint", "unwritable")

    __slots__ = ("_binary", "_bounds", "_overflow", "_size", "_width")

    _binary: Binary
    _bounds: Bounds | None
    _overflow: bool
    _size: IntegerSize | None
    _width: Width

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
        width: Width = "binary64",
        refuse_overflow: bool = False,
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
        held_width = _width(width)
        binary = BINARY32 if held_width == "binary32" else BINARY64
        held = held_size(size)
        options = bound_options(min, exclusive_min, max, exclusive_max, multiple_of)
        setting = object.__setattr__
        setting(self, "_width", held_width)
        setting(self, "_binary", binary)
        setting(self, "_overflow", check_switch("refuse_overflow", refuse_overflow))
        setting(self, "_size", held)
        setting(
            self,
            "_bounds",
            Bounds(options, held, binary) if any(v is not None for v in options.values()) else None,
        )

    # The options.

    @property
    def width(self) -> Width:
        return self._width

    @property
    def refuse_overflow(self) -> bool:
        return self._overflow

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

    def read(self, text: str, /, pos: int = 0, endpos: int = END) -> float:
        """
        The float of the width nearest the number that the text, or the range of it, is.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``NumberSyntaxError`` or a ``NumberConstraintError``.
            TypeError: if the text is no ``str``, or ``pos`` or ``endpos`` is no index the host
                takes, by ``operator.index``: an ``int``, a ``bool`` among them, or an object of
                ``__index__``.
        """
        result: float = self._answer(self._judged, text, pos, endpos)
        return result

    def try_read(self, text: str, /, pos: int = 0, endpos: int = END) -> float | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        result: float | None = self._quiet(self._judged, text, pos, endpos)
        return result

    def read_hex_float(self, text: str, /, pos: int = 0, endpos: int = END) -> float:
        """
        The float of the width nearest the hexadecimal float that the text, or the range of it,
        is, such as ``0x1.8p3``: its significand's digits times two to the power of its exponent.
        A finite text that rounds to an infinity is refused for ``REFUSE_OVERFLOW``, always.
        """
        result: float = self._answer(self._hex, text, pos, endpos)
        return result

    def try_read_hex_float(self, text: str, /, pos: int = 0, endpos: int = END) -> float | None:
        """As ``read_hex_float``, with None in place of a refusal."""
        result: float | None = self._quiet(self._hex, text, pos, endpos)
        return result

    def is_valid_hex_float(self, text: str, /, pos: int = 0, endpos: int = END) -> bool:
        """Whether ``read_hex_float`` would answer, and not refuse, the text or its range."""
        return self._valid(self._hex, text, pos, endpos)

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

    def write(self, value: float, /) -> str:
        """
        The shortest text of the float, which ``read`` reads back to the same float, a NaN to a
        NaN.

        Raises:
            Exception: what the format's ``write_refusal`` answers: its ``unwritable`` of a float
                no binary32 holds, given to a format of ``width="binary32"``, and otherwise where
                ``read`` would refuse the text, for its length, a run past a bound on digits, a
                special value, a bound or the step.
            TypeError: if the value is no ``float``.
        """
        text = self._spelt(value)
        if text is None:
            raise self._write_refusal.unwritable(self, "WIDTH")
        return self._written(text, self._judged)

    def is_writable(self, value: float, /) -> bool:
        """Whether ``write`` writes the float, and does not refuse it. A wrong type raises."""
        text = self._spelt(value)
        return text is not None and self._writable(text, self._judged)

    def write_str(self, text: str, /) -> str:
        """The text as it is given, a plain ``str``, where ``read_str`` reads it."""
        return self._written_str(text, self._judged)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of it."""
        return self._writable_str(text, self._judged)

    def _spelt(self, value: object) -> str | None:
        if not is_a(value, float):
            raise TypeError(f"the value must be a float, not {type(value).__name__}")
        # The float's own value, which a subclass's methods do not change.
        plain = float.__float__(value)
        binary32 = self._binary is BINARY32
        if binary32 and not is_binary32(plain):
            return None
        special = spell_special(plain)
        if special is not None:
            return special
        return spell_float(plain, binary32, self._grammar.refuse_exponent)

    # The judgement.

    def _judged(self, text: str, start: int, end: int) -> float | Fault:
        grammar = self._grammar
        found = grammar._judge_number(text, start, end)
        if isinstance(found, Fault):
            return found
        bounds = self._bounds
        if found["nan"] is not None or found["infinity"] is not None:
            if found["nan"] is not None and bounds is not None:
                return syntax_fault("NAN", start)
            value = special_float(found)
            broken = None if bounds is None else bounds.judge_float(value, None)
            return value if broken is None else broken
        value = nearest_of(found, self._binary)
        if math.isinf(value) and (self._overflow or not grammar.allow_special_values):
            return Fault("CONSTRAINT", "REFUSE_OVERFLOW")
        if bounds is None:
            return value
        broken = bounds.judge_float(value, exact(found) if bounds.step is not None else None)
        return value if broken is None else broken

    def _hex(self, text: str, start: int, end: int) -> float | Fault:
        found = self._grammar._judge_hex_float(text, start, end)
        if isinstance(found, Fault):
            return found
        value = hex_nearest(found, self._binary)
        if math.isinf(value):
            return Fault("CONSTRAINT", "REFUSE_OVERFLOW")
        bounds = self._bounds
        if bounds is None:
            return value
        broken = bounds.judge_float(value, hex_exact(found) if bounds.step is not None else None)
        return value if broken is None else broken

    # What makes two alike.

    def _own(self) -> dict[str, Any]:
        own: dict[str, Any] = {}
        if self._width != "binary64":
            own["width"] = self._width
        if self._overflow:
            own["refuse_overflow"] = True
        if self._size is not None:
            own["size"] = self._size
        if self._bounds is not None:
            own.update(self._bounds.given())
        return own

    def _key(self) -> tuple[object, ...]:
        bounds = None if self._bounds is None else self._bounds.settings()
        return self._width, self._overflow, self._size, bounds


def _option(bounds: Bounds | None, name: str) -> int | Decimal | None:
    return None if bounds is None else bounds.given().get(name)
