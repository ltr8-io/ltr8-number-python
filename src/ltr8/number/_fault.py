"""Why a text or a value is refused, as plain data, and the library's own refusal of it."""

from typing import Literal, NamedTuple, TypeAlias

from ._errors import (
    Constraint,
    Limit,
    NumberConstraintError,
    NumberLimitError,
    NumberParserError,
    NumberSyntaxError,
    Reason,
)

FaultKind: TypeAlias = Literal["SYNTAX", "LENGTH", "SIZE", "BOUND", "CONSTRAINT", "LIMIT"]


class Fault(NamedTuple):
    """
    Why a text, or a value, is refused, as plain data: a quiet read and a check make this and no
    exception, and only the raising read turns it into one.
    """

    kind: FaultKind
    # The reason, the constraint or the limit.
    name: str
    index: int | None = None  # type: ignore[assignment]
    count: int | None = None  # type: ignore[assignment]
    bound: object = None


def syntax_fault(reason: Reason, at: int) -> Fault:
    return Fault("SYNTAX", reason, at)


def opening_fault(at: int, end: int) -> Fault:
    """The refusal at the end of the longest prefix: ``END`` where it is the whole range."""
    return Fault("SYNTAX", "END" if at == end else "CHARACTER", at)


_MESSAGES: dict[str, str] = {
    "END": "the text ends at index {}, before the number is complete",
    # The character at the index is not named: a refusal holds nothing of the text.
    "CHARACTER": "no number goes on at index {}",
    "DECIMAL": "a decimal, at index {}, where an integer is read",
    "SPECIAL_VALUE": "a special value at index {} is neither an integer nor a decimal",
    "NAN": "a NaN at index {}, which the format does not read",
    "INFINITY": "an infinity at index {}, which the format does not read",
}


def syntax_error(reason: Reason, at: int) -> NumberSyntaxError:
    return NumberSyntaxError(_MESSAGES[reason].format(at), reason, at)


def length_error(constraint: Constraint, count: int | None, bound: int) -> NumberConstraintError:
    if constraint == "MIN_LENGTH":
        message = f"the text is shorter than the minimum length of {bound} code points"
    elif count is None:
        message = f"the value has more than {bound} digits when it is written out with no exponent"
    else:
        message = f"the text is longer than the maximum length of {bound} code points"
    return NumberConstraintError(message, constraint, bound, None, count)


def limit_error(limit: Limit, bound: int, at: int | None) -> NumberLimitError:
    if limit == "EXPONENT":
        message = "the exponent of the value is outside the range of decimal128, -6176 to 6144"
    else:
        # The ends of an unsigned integer of 64 bits are 0 and 2**64 - 1, and neither is an end of
        # a signed one.
        kind = "an unsigned" if bound in (0, 2**64 - 1) else "a signed"
        message = f"the value at index {at} is outside the range of {kind} integer of 64 bits"
    return NumberLimitError(message, limit, bound, at)


def error_of(fault: Fault) -> NumberParserError:
    """The library's own refusal of a fault of the grammar: its syntax and its lengths."""
    if fault.kind == "SYNTAX":
        return syntax_error(fault.name, fault.index)  # type: ignore[arg-type]
    return length_error(fault.name, fault.count, fault.bound)  # type: ignore[arg-type]
