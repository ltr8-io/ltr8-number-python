"""What the formats share: a grammar, two refusals, the reads of a text and the write rule."""

import importlib
import sys
from collections.abc import Callable
from typing import Any, ClassVar, TypeVar

from ._bounds import shown_bound
from ._errors import Constraint, NumberConstraintError, NumberTextError, TextReason
from ._fault import Fault, length_error, limit_error, syntax_error
from ._grammar import NumberGrammar, span
from ._kind import is_a
from ._spell import Spelt

T = TypeVar("T")
END = sys.maxsize

_BROKEN: dict[str, str] = {
    "MIN": "the value is below the format's min",
    "EXCLUSIVE_MIN": "the value is not above the format's exclusive_min",
    "MAX": "the value is above the format's max",
    "EXCLUSIVE_MAX": "the value is not below the format's exclusive_max",
    "MULTIPLE_OF": "the value is not a multiple of the format's multiple_of",
    "REFUSE_OVERFLOW": "the value rounds to an infinity",
}


def constraint_error(constraint: Constraint) -> NumberConstraintError:
    """The library's refusal of a value by a bound, the step or ``refuse_overflow``."""
    return NumberConstraintError(_BROKEN[constraint], constraint)


def size_error(size: Any) -> NumberConstraintError:
    kind = "signed" if size.signed else "unsigned"
    return NumberConstraintError(
        f"the value is outside the {kind} size of {size.bits} bits", "SIZE", size.bits, size.signed
    )


class LibraryReadRefusal:
    """
    The library's refusal of a read, which holds nothing of what it is handed: each method answers
    the library's own error, of the reason, the constraint or the limit and their figures alone.
    """

    __slots__ = ("_owner",)

    _owner: str

    def __init__(self, owner: str) -> None:
        object.__setattr__(self, "_owner", owner)

    def syntax(  # noqa: PLR0917 -- as the protocol takes them
        self, text: str, pos: int, endpos: int, fmt: object, reason: Any, index: int, /
    ) -> Exception:
        return syntax_error(reason, index)

    def length(  # noqa: PLR0917 -- as the protocol takes them
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: object,
        constraint: Any,
        count: int | None,
        bound: int,
        /,
    ) -> Exception:
        return length_error(constraint, count, bound)

    def size(self, text: str, pos: int, endpos: int, fmt: object, size: Any, /) -> Exception:
        return size_error(size)

    def bound(  # noqa: PLR0917 -- as the protocol takes them
        self, text: str, pos: int, endpos: int, fmt: object, constraint: Any, bound: object, /
    ) -> Exception:
        return constraint_error(constraint)

    def constraint(
        self, text: str, pos: int, endpos: int, fmt: object, constraint: Any, /
    ) -> Exception:
        return constraint_error(constraint)

    def limit(  # noqa: PLR0917 -- as the protocol takes them
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: object,
        limit: Any,
        bound: int,
        index: int | None = None,
        /,
    ) -> Exception:
        return limit_error(limit, bound, index)

    def __repr__(self) -> str:
        return f"{self._owner}.DEFAULT_READ_REFUSAL"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("the library's refusal does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return _library_refusal, (self._owner, "DEFAULT_READ_REFUSAL")


class LibraryWriteRefusal:
    """The library's refusal of a write, which holds nothing of what it is handed."""

    __slots__ = ("_owner",)

    _owner: str

    def __init__(self, owner: str) -> None:
        object.__setattr__(self, "_owner", owner)

    def syntax(self, text: str, fmt: object, reason: Any, index: int, /) -> Exception:
        return syntax_error(reason, index)

    def length(self, fmt: object, constraint: Any, count: int, bound: int, /) -> Exception:
        return length_error(constraint, count, bound)

    def size(self, text: str, fmt: object, size: Any, /) -> Exception:
        return size_error(size)

    def bound(self, text: str, fmt: object, constraint: Any, bound: object, /) -> Exception:
        return constraint_error(constraint)

    def constraint(self, text: str, fmt: object, constraint: Any, /) -> Exception:
        return constraint_error(constraint)

    def limit(self, text: str, fmt: object, limit: Any, bound: int, /) -> Exception:
        return limit_error(limit, bound, None)

    def unwritable(self, fmt: object, reason: TextReason, /) -> Exception:
        return NumberTextError(
            "the float is no binary32, and a format of width binary32 writes none", reason
        )

    def __repr__(self) -> str:
        return f"{self._owner}.DEFAULT_WRITE_REFUSAL"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("the library's refusal does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return _library_refusal, (self._owner, "DEFAULT_WRITE_REFUSAL")


def _library_refusal(owner: str, name: str) -> object:
    """The library's refusal of a format, by the names it is published by."""
    package = importlib.import_module(__name__.rpartition(".")[0])
    return getattr(getattr(package, owner), name)


def checked_refusal(name: str, given: object, methods: tuple[str, ...]) -> None:
    for method in methods:
        if not callable(getattr(given, method, None)):
            raise TypeError(f"{name} has no method {method}, which a refusal answers")


def plain_range(text: str, start: int, end: int) -> str:
    """The range as a plain ``str``: the text itself where it is one and is all of it."""
    if start == 0 and end == str.__len__(text) and type(text) is str:
        return text
    return str.__getitem__(text, slice(start, end))


def checked_text(text: object) -> str:
    if not is_a(text, str):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    return text


def checked_value(value: object) -> None:
    if not callable(value):
        raise TypeError(f"value must be a function, not {type(value).__name__}")


def made(answer: T) -> T:
    if answer is None:
        raise TypeError("the value function answered None, which no read answers")
    return answer


_GRAMMAR = (
    "allow_plus_sign",
    "allow_leading_point",
    "allow_separators",
    "allow_radix_prefixes",
    "allow_special_values",
    "allow_leading_zeros",
    "refuse_exponent",
    "max_integer_digits",
    "max_decimal_integer_digits",
    "max_fraction_digits",
    "min_length",
    "max_length",
)


class Format:
    """
    What every format holds: the grammar of its options, its read refusal and its write refusal.
    Each format's own judgement answers a value or a ``Fault``, and only a raising read or write
    hands a fault to a refusal.
    """

    __slots__ = ("_grammar", "_read_refusal", "_write_refusal")

    _READS: ClassVar[tuple[str, ...]]
    _WRITES: ClassVar[tuple[str, ...]]
    _DEFAULT_READ: ClassVar[Any]
    _DEFAULT_WRITE: ClassVar[Any]

    _grammar: NumberGrammar
    _read_refusal: Any
    _write_refusal: Any

    def _start(self, grammar: dict[str, Any], read_refusal: object, write_refusal: object) -> None:
        reading = self._DEFAULT_READ if read_refusal is None else read_refusal
        writing = self._DEFAULT_WRITE if write_refusal is None else write_refusal
        checked_refusal("read_refusal", reading, self._READS)
        checked_refusal("write_refusal", writing, self._WRITES)
        setting = object.__setattr__
        setting(self, "_grammar", NumberGrammar(**grammar))
        setting(self, "_read_refusal", reading)
        setting(self, "_write_refusal", writing)

    # The options of the grammar.

    @property
    def allow_plus_sign(self) -> bool:
        return self._grammar.allow_plus_sign

    @property
    def allow_leading_point(self) -> bool:
        return self._grammar.allow_leading_point

    @property
    def allow_separators(self) -> bool:
        return self._grammar.allow_separators

    @property
    def allow_radix_prefixes(self) -> bool:
        return self._grammar.allow_radix_prefixes

    @property
    def allow_special_values(self) -> bool:
        return self._grammar.allow_special_values

    @property
    def allow_leading_zeros(self) -> bool:
        return self._grammar.allow_leading_zeros

    @property
    def refuse_exponent(self) -> bool:
        return self._grammar.refuse_exponent

    @property
    def max_integer_digits(self) -> int | None:
        return self._grammar.max_integer_digits

    @property
    def max_decimal_integer_digits(self) -> int | None:
        return self._grammar.max_decimal_integer_digits

    @property
    def max_fraction_digits(self) -> int | None:
        return self._grammar.max_fraction_digits

    @property
    def min_length(self) -> int:
        return self._grammar.min_length

    @property
    def max_length(self) -> int:
        return self._grammar.max_length

    # The reads, by the judgement each is given.

    def _answer(
        self, judged: Callable[[str, int, int], Any], text: str, pos: int, endpos: int
    ) -> Any:
        start, end = span(text, pos, endpos)
        found = judged(text, start, end)
        if isinstance(found, Fault):
            raise self._refused_read(text, start, end, found)
        return found

    def _quiet(
        self, judged: Callable[[str, int, int], Any], text: str, pos: int, endpos: int
    ) -> Any:
        start, end = span(text, pos, endpos)
        found = judged(text, start, end)
        return None if isinstance(found, Fault) else found

    def _as_given(
        self, judged: Callable[[str, int, int], Any], text: str, pos: int, endpos: int
    ) -> str:
        start, end = span(text, pos, endpos)
        found = judged(text, start, end)
        if isinstance(found, Fault):
            raise self._refused_read(text, start, end, found)
        return plain_range(text, start, end)

    def _quiet_as_given(
        self, judged: Callable[[str, int, int], Any], text: str, pos: int, endpos: int
    ) -> str | None:
        start, end = span(text, pos, endpos)
        found = judged(text, start, end)
        return None if isinstance(found, Fault) else plain_range(text, start, end)

    def _valid(
        self, judged: Callable[[str, int, int], Any], text: str, pos: int, endpos: int
    ) -> bool:
        start, end = span(text, pos, endpos)
        return not isinstance(judged(text, start, end), Fault)

    def _refused_read(  # noqa: PLR0911 -- one answer of each kind of fault
        self, text: str, start: int, end: int, fault: Fault
    ) -> Any:
        refusal = self._read_refusal
        kind = fault.kind
        if kind == "SYNTAX":
            return refusal.syntax(text, start, end, self, fault.name, fault.index)
        if kind == "LENGTH":
            return refusal.length(text, start, end, self, fault.name, fault.count, fault.bound)
        if kind == "SIZE":
            return refusal.size(text, start, end, self, fault.bound)
        if kind == "BOUND":
            return refusal.bound(text, start, end, self, fault.name, fault.bound)
        if kind == "CONSTRAINT":
            return refusal.constraint(text, start, end, self, fault.name)
        if fault.index is None:
            return refusal.limit(text, start, end, self, fault.name, fault.bound)
        return refusal.limit(text, start, end, self, fault.name, fault.bound, fault.index)

    # The writes: a text spelt, judged as the read of it would judge it.

    def _judged_write(
        self, spelt: Spelt, judged: Callable[[str, int, int], Any]
    ) -> tuple[str, Fault | None]:
        if isinstance(spelt, int):
            maximum = self._grammar.max_length
            return "", Fault("LENGTH", "MAX_LENGTH", None, spelt, maximum)
        found = judged(spelt, 0, len(spelt))
        return spelt, found if isinstance(found, Fault) else None

    def _written(self, spelt: Spelt, judged: Callable[[str, int, int], Any]) -> str:
        text, fault = self._judged_write(spelt, judged)
        if fault is not None:
            raise self._refused_write(text, fault)
        return text

    def _writable(self, spelt: Spelt, judged: Callable[[str, int, int], Any]) -> bool:
        return self._judged_write(spelt, judged)[1] is None

    def _written_str(self, text: str, judged: Callable[[str, int, int], Any]) -> str:
        checked_text(text)
        size = str.__len__(text)
        found = judged(text, 0, size)
        if isinstance(found, Fault):
            raise self._refused_write(text, found)
        return plain_range(text, 0, size)

    def _writable_str(self, text: str, judged: Callable[[str, int, int], Any]) -> bool:
        checked_text(text)
        return not isinstance(judged(text, 0, str.__len__(text)), Fault)

    def _refused_write(self, text: str, fault: Fault) -> Any:
        refusal = self._write_refusal
        kind = fault.kind
        if kind == "SYNTAX":
            return refusal.syntax(text, self, fault.name, fault.index)
        if kind == "LENGTH":
            return refusal.length(self, fault.name, fault.count, fault.bound)
        if kind == "SIZE":
            return refusal.size(text, self, fault.bound)
        if kind == "BOUND":
            return refusal.bound(text, self, fault.name, fault.bound)
        if kind == "CONSTRAINT":
            return refusal.constraint(text, self, fault.name)
        return refusal.limit(text, self, fault.name, fault.bound)

    # What makes two alike.

    def _own(self) -> dict[str, Any]:
        """The options of the format's own that are not the defaults."""
        raise NotImplementedError

    def _key(self) -> tuple[object, ...]:
        raise NotImplementedError

    def _given(self) -> dict[str, Any]:
        given = {**self._grammar._given(), **self._own()}
        if self._read_refusal is not self._DEFAULT_READ:
            given["read_refusal"] = self._read_refusal
        if self._write_refusal is not self._DEFAULT_WRITE:
            given["write_refusal"] = self._write_refusal
        return given

    def _alike(self) -> tuple[object, ...]:
        return (
            type(self),
            self._grammar._settings(),
            *self._key(),
            self._read_refusal,
            self._write_refusal,
        )

    def __eq__(self, other: object) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        return self._alike() == other._alike()

    def __hash__(self) -> int:
        return hash(self._alike())

    def __repr__(self) -> str:
        options = ", ".join(f"{name}={_shown(value)}" for name, value in self._given().items())
        return f"{type(self).__name__}({options})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError(f"a {type(self).__name__} does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"a {type(self).__name__} does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return _remade, (type(self), self._given())


def _remade(kind: type[T], given: dict[str, Any]) -> T:
    return kind(**given)


def _shown(option: object) -> str:
    if is_a(option, int) and not is_a(option, bool):
        return shown_bound(option)
    return repr(option)


GRAMMAR_OPTIONS = _GRAMMAR
