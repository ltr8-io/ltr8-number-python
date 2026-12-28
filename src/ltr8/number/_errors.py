"""The refusals of a text, and of a value written."""

from typing import Literal, TypeAlias

# A minor version may add a reason; a caller that matches every reason keeps a default arm.
Reason: TypeAlias = Literal["CHARACTER", "END", "DECIMAL", "SPECIAL_VALUE", "NAN", "INFINITY"]
# A minor version may add a constraint; a caller that matches every constraint keeps a default arm.
Constraint: TypeAlias = Literal[
    "MIN_LENGTH",
    "MAX_LENGTH",
    "REFUSE_OVERFLOW",
    "SIZE",
    "MIN",
    "EXCLUSIVE_MIN",
    "MAX",
    "EXCLUSIVE_MAX",
    "MULTIPLE_OF",
    "MAX_INTEGER_DIGITS",
]
# A minor version may add a limit; a caller that matches every limit keeps a default arm.
Limit: TypeAlias = Literal["EXPONENT", "RANGE"]
# A minor version may add a reason; a caller that matches every reason keeps a default arm.
TextReason: TypeAlias = Literal["WIDTH"]
LengthConstraint: TypeAlias = Literal["MIN_LENGTH", "MAX_LENGTH"]


class NumberParserError(ValueError):
    """
    Raised by every read when it refuses a text, and by a write where the read of the text it would
    write refuses that. It is always a ``NumberSyntaxError``, a ``NumberConstraintError`` or a
    ``NumberLimitError``, and no other. A later version may add a kind, so a caller keeps a default
    arm. The name is the one released, though a format raises it now.
    """


class NumberSyntaxError(NumberParserError):
    """
    Raised when a text is not a number of the format, or is one that the type read to cannot hold.

    ``str(error)`` is for reading and may be logged whatever the text. It states the reason and the
    index, and shows no character of the text. No attribute holds the text. The traceback of an
    error that was caught does, with the document a number was read from, as that of any exception
    holds what its frames did: ``error.with_traceback(None)`` lets go of it.

    Attributes:
        reason: Why the text was refused.

            - ``'CHARACTER'``: no text of the grammar goes on with the character at ``index``.
            - ``'END'``: the text ends, at ``index``, before the number is complete.
            - ``'DECIMAL'``: a decimal, read to an integer. ``index`` is of its point, or of the
              exponent's letter where there is no point.
            - ``'SPECIAL_VALUE'``: a NaN or an infinity, read to a type that holds none.
            - ``'NAN'``: ``.nan`` whole, where the format reads no special value, or a NaN read
              by a float format of a bound or a step. ``index`` is its start.
            - ``'INFINITY'``: an infinity whole, where the format reads no special value.
              ``index`` is its start, its sign where it has one.
        index: Where, as an index into the text passed, and not into the part that ``pos`` and
            ``endpos`` gave. Of a write, into the text the write would have written.
    """

    reason: Reason
    index: int

    def __init__(self, message: str, reason: Reason, index: int) -> None:
        # All three are the exception's args, so that it pickles and copies as any exception does.
        super().__init__(message, reason, index)
        self.reason = reason
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class NumberConstraintError(NumberParserError):
    """
    Raised when a text or its value breaks an option: a length, the size, a bound or the step. The
    text is not malformed, so this is no ``NumberSyntaxError`` and has no index. One refused for
    its length may be no number at all, since the length is judged first.

    ``str(error)`` is for reading, and shows nothing of the text: it states the option and its
    figures.

    Attributes:
        constraint: The option broken, by its name in upper case, such as ``'MAX_LENGTH'`` or
            ``'EXCLUSIVE_MIN'``. ``'MAX_LENGTH'`` is also the refusal of an ``int`` that has more
            digits than that when it is written out with no exponent. ``'REFUSE_OVERFLOW'``
            refuses a finite text that rounds to an infinity. ``'SIZE'`` refuses an integer
            outside the format's size. ``'MAX_INTEGER_DIGITS'`` is the refusal of
            ``DecimalWriter``.
        bound: The figure the option holds, an ``int``: the length of ``'MIN_LENGTH'`` and
            ``'MAX_LENGTH'``, the bits of ``'SIZE'``, the digits of ``'MAX_INTEGER_DIGITS'``;
            ``None`` for every other constraint.
        signed: Of ``'SIZE'``, whether the size is signed; ``None`` for every other constraint.
        count: Of a length, the code points of the text read, or of the text a write would have
            written; ``None`` for every other constraint, and for an ``int`` whose text is within
            ``max_length`` and whose digits written out broke it.
    """

    constraint: Constraint
    bound: int | None
    signed: bool | None
    count: int | None

    def __init__(
        self,
        message: str,
        constraint: Constraint,
        bound: int | None = None,
        signed: bool | None = None,
        count: int | None = None,
    ) -> None:
        super().__init__(message, constraint, bound, signed, count)
        self.constraint = constraint
        self.bound = bound
        self.signed = signed
        self.count = count

    def __str__(self) -> str:
        return str(self.args[0])


class NumberLimitError(NumberParserError):
    """
    Raised when a text passes a limit that no option moves: its value is to be stored another way,
    or read by another reader. It holds nothing of the text, and ``str(error)`` is safe to log.

    Attributes:
        limit: Which limit.

            - ``'EXPONENT'``: a ``Decimal`` whose value is not zero and whose leading digit's power
              of ten is outside IEEE 754 decimal128's, -6,176 to 6,144. It is judged after
              ``'MAX_LENGTH'`` and before the bounds. ``index`` is ``None``.
            - ``'RANGE'``: a value that the integer read to cannot hold: of ``read_int64``, a
              signed integer of 64 bits, and of ``read_uint64``, an unsigned one. ``index`` is the
              first character of the number.
        bound: The limit's figure, an ``int``, on the side the value passed: -6,176 or 6,144 for
            ``'EXPONENT'``, and the end of the read's range for ``'RANGE'``: -2^63 or 2^63 - 1, or
            0 or 2^64 - 1.
        index: Where, as an index into the text passed, and not into the part that ``pos`` and
            ``endpos`` gave, or ``None`` where the limit names no position.
    """

    limit: Limit
    bound: int
    index: int | None

    def __init__(self, message: str, limit: Limit, bound: int, index: int | None) -> None:
        super().__init__(message, limit, bound, index)
        self.limit = limit
        self.bound = bound
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class NumberTextError(ValueError):
    """
    Raised by a write of a value that no text of the format spells. It is no
    ``NumberParserError``: no read refuses it, since the read gives no such value.

    Attributes:
        reason: Why. ``'WIDTH'``: a ``float`` given to a format of ``width="binary32"`` that no
            binary32 holds.
    """

    reason: TextReason

    def __init__(self, message: str, reason: TextReason) -> None:
        super().__init__(message, reason)
        self.reason = reason

    def __str__(self) -> str:
        return str(self.args[0])
