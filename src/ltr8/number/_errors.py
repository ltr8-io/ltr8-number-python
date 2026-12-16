"""The refusals of a text."""

from typing import Literal, TypeAlias

# A minor version may add a reason; a caller that matches every reason keeps a default arm.
Reason: TypeAlias = Literal["CHARACTER", "END", "DECIMAL", "SPECIAL_VALUE", "RANGE"]
# A minor version may add a constraint; a caller that matches every constraint keeps a default arm.
Constraint: TypeAlias = Literal[
    "MIN_LENGTH",
    "MAX_LENGTH",
    "EXPONENT",
    "MIN",
    "EXCLUSIVE_MIN",
    "MAX",
    "EXCLUSIVE_MAX",
    "MULTIPLE_OF",
]


class NumberError(ValueError):
    """
    Raised by every read when it refuses a text. It is always a ``NumberSyntaxError`` or a
    ``NumberConstraintError``.
    """


class NumberSyntaxError(NumberError):
    """
    Raised when a text is not a number of the grammar, or is one that the type read to cannot hold.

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
            - ``'SPECIAL_VALUE'``: a NaN or an infinity, read to an integer or a ``Decimal``.
            - ``'RANGE'``: a value that a signed integer of 64 bits cannot hold, or one that rounds
              to an infinity under ``refuse_overflow``.
        index: Where, as an index into the text passed, and not into the part that ``pos`` and
            ``endpos`` gave.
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


class NumberConstraintError(NumberError):
    """
    Raised when a text or its value breaks an option: a length of the grammar, or a bound or the
    step of the parser. The text is not malformed, so this is no ``NumberSyntaxError`` and has no
    index. One refused for its length may be no number at all, since the length is judged first.

    ``str(error)`` is for reading, and shows nothing of the text: it states the option and, for a
    length, the limit.

    Attributes:
        constraint: The option broken, by its name in upper case, such as ``'MAX_LENGTH'`` or
            ``'EXCLUSIVE_MIN'``. ``'MAX_LENGTH'`` is also the refusal of an ``int`` that has more
            digits than that when it is written out with no exponent. ``'EXPONENT'`` is the rule,
            and no option, of a ``Decimal``: its value is not zero and the power of ten of its
            leading digit is outside IEEE 754 decimal128's, -6,176 to 6,144. It is judged after
            ``'MAX_LENGTH'`` and before the bounds.
    """

    constraint: Constraint

    def __init__(self, message: str, constraint: Constraint) -> None:
        super().__init__(message, constraint)
        self.constraint = constraint

    def __str__(self) -> str:
        return str(self.args[0])
