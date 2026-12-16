"""What a refusal carries: its type, its reason and index or its option, and its message."""

import copy
import gc
import math
import pickle
import weakref
from decimal import Decimal
from typing import Any

import pytest

from ltr8.number import (
    NumberConstraintError,
    NumberGrammar,
    NumberLimitError,
    NumberParser,
    NumberParserError,
    NumberSyntaxError,
)

WIDE = NumberGrammar(allow_special_values=True)
PARSER = NumberParser(WIDE, refuse_overflow=True)


@pytest.mark.parametrize(
    ("read", "text", "reason", "index", "message"),
    [
        ("parse_float", "1.x", "CHARACTER", 2, "no number goes on at index 2"),
        ("parse_float", "1\n", "CHARACTER", 1, "no number goes on at index 1"),
        ("parse_float", "1\u202e", "CHARACTER", 1, "no number goes on at index 1"),
        ("parse_float", "1\ud800", "CHARACTER", 1, "no number goes on at index 1"),
        # A digit of another script is no digit, to any read.
        ("parse_int", "\u0661", "CHARACTER", 0, "no number goes on at index 0"),
        ("parse_int", "1\u0661", "CHARACTER", 1, "no number goes on at index 1"),
        ("parse_float", "1.1\uff11", "CHARACTER", 3, "no number goes on at index 3"),
        ("parse_float", "1.", "END", 2, "the text ends at index 2, before the number is complete"),
        ("parse_float", "", "END", 0, "the text ends at index 0, before the number is complete"),
        ("parse_int", "1.0", "DECIMAL", 1, "a decimal, at index 1, where an integer is read"),
        ("parse_int64", "-1e3", "DECIMAL", 2, "a decimal, at index 2, where an integer is read"),
        (
            "parse_decimal",
            ".nan",
            "SPECIAL_VALUE",
            0,
            "a special value at index 0 is neither an integer nor a decimal",
        ),
    ],
)
def test_says_why_and_where(read: str, text: str, reason: str, index: int, message: str) -> None:
    with pytest.raises(NumberSyntaxError) as caught:
        getattr(PARSER, read)(text)
    error = caught.value
    assert (error.reason, error.index, str(error)) == (reason, index, message)
    # From a range, the index is into the whole text.
    with pytest.raises(NumberSyntaxError) as caught:
        getattr(PARSER, read)(f"1, {text} ", 3, 3 + len(text))
    assert (caught.value.reason, caught.value.index) == (reason, index + 3)


@pytest.mark.parametrize(
    ("read", "text", "reason", "message"),
    [
        (
            "parse_int",
            "xx.nan",
            "SPECIAL_VALUE",
            "a special value at index 2 is neither an integer nor a decimal",
        ),
        (
            "parse_decimal",
            "xx-.inf",
            "SPECIAL_VALUE",
            "a special value at index 2 is neither an integer nor a decimal",
        ),
    ],
)
def test_states_the_index_of_a_value_in_a_part_of_a_text(
    read: str, text: str, reason: str, message: str
) -> None:
    with pytest.raises(NumberSyntaxError) as caught:
        getattr(PARSER, read)(text, 2)
    assert (caught.value.reason, caught.value.index, str(caught.value)) == (reason, 2, message)


@pytest.mark.parametrize(
    ("options", "constraint", "message"),
    [
        ({"min": 6}, "MIN", "the value is below the parser's min"),
        (
            {"exclusive_min": 5},
            "EXCLUSIVE_MIN",
            "the value is not above the parser's exclusive_min",
        ),
        ({"max": Decimal("4.9")}, "MAX", "the value is above the parser's max"),
        (
            {"exclusive_max": 5},
            "EXCLUSIVE_MAX",
            "the value is not below the parser's exclusive_max",
        ),
        (
            {"multiple_of": 2},
            "MULTIPLE_OF",
            "the value is not a multiple of the parser's multiple_of",
        ),
    ],
)
def test_names_the_option(options: dict[str, Any], constraint: str, message: str) -> None:
    with pytest.raises(NumberConstraintError) as caught:
        NumberParser(**options).parse_int("5")
    assert (caught.value.constraint, str(caught.value)) == (constraint, message)


def test_names_a_length_of_the_text() -> None:
    grammar = NumberGrammar(min_length=2, max_length=3)
    with pytest.raises(NumberConstraintError) as caught:
        grammar.parse("x")
    assert caught.value.constraint == "MIN_LENGTH"
    assert str(caught.value) == "the text is shorter than the minimum length of 2 code points"
    with pytest.raises(NumberConstraintError) as caught:
        grammar.parse("\u00e9\u00e9\u00e9\u00e9")
    assert caught.value.constraint == "MAX_LENGTH"
    assert str(caught.value) == "the text is longer than the maximum length of 3 code points"


def _errors() -> list[NumberParserError]:
    errors: list[NumberParserError] = []
    for text in ("1.x", "1" * 129):
        with pytest.raises(NumberParserError) as caught:
            PARSER.parse_int(text)
        errors.append(caught.value)
    return errors


def test_is_one_of_two_types_of_value_error() -> None:
    syntax, constraint = _errors()
    assert type(syntax) is NumberSyntaxError
    assert type(constraint) is NumberConstraintError
    assert isinstance(syntax, ValueError)
    assert isinstance(constraint, ValueError)
    assert not issubclass(NumberSyntaxError, NumberConstraintError)
    assert not issubclass(NumberConstraintError, NumberSyntaxError)
    assert not hasattr(constraint, "index")
    # It answers for a text that was no number to begin with, as for any other.
    assert syntax.__cause__ is None
    assert syntax.__context__ is None


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_pickles_and_copies_whole(protocol: int) -> None:
    for error in _errors():
        error.add_note("in the third row")
        marked: Any = error
        marked.row = 3
        for restored in (
            pickle.loads(pickle.dumps(error, protocol)),
            copy.copy(error),
            copy.deepcopy(error),
        ):
            assert type(restored) is type(error)
            assert vars(restored) == vars(error)
            assert str(restored) == str(error)
            assert restored.args == error.args


def test_keeps_nothing_of_the_text() -> None:
    document = "[" * 100_000
    with pytest.raises(NumberSyntaxError) as caught:
        PARSER.parse_int(document, 10, 20)
    assert len(pickle.dumps(caught.value)) < 300


class _Document(str):
    """A ``str`` that can be watched for when nothing holds it."""

    __slots__ = ("__weakref__",)


def test_holds_the_text_by_its_traceback_alone() -> None:
    def refusal() -> tuple[NumberParserError, weakref.ref[_Document]]:
        document = _Document("[1.x]")
        try:
            PARSER.parse_float(document, 1, 4)
        except NumberParserError as error:
            return error, weakref.ref(document)
        raise AssertionError("the text was not refused")

    error, document = refusal()
    gc.collect()
    assert document() is not None
    error.with_traceback(None)
    gc.collect()
    assert document() is None


class _Odd(str):
    """A ``str`` whose own methods say what is not so: a ``str`` subclass such as ``Markup``."""

    __slots__ = ()

    def __getitem__(self, key: Any) -> Any:
        return "X" if isinstance(key, int) else _Odd("X" * len(range(*key.indices(len(self)))))

    def __repr__(self) -> str:
        return "<Odd>"


@pytest.mark.parametrize("read", ["parse_float", "parse_int", "parse_decimal"])
def test_a_subclass_is_refused_where_its_str_is(read: str) -> None:
    with pytest.raises(NumberSyntaxError) as caught:
        getattr(PARSER, read)(_Odd("1$"))
    assert (caught.value.reason, caught.value.index) == ("CHARACTER", 1)
    # In a part of a larger text, whose index counts from the start of the text.
    with pytest.raises(NumberSyntaxError) as ranged:
        getattr(PARSER, read)(_Odd("[1$]"), 1, 3)
    assert (ranged.value.reason, ranged.value.index) == ("CHARACTER", 2)
    with pytest.raises(NumberSyntaxError) as scanned:
        WIDE.scan(_Odd("1$"), 1)
    assert (scanned.value.reason, scanned.value.index) == ("CHARACTER", 1)


# Every way to refuse, with a text made of what no message of the library says: the letters QZX, and
# the digits 7654321 of a value, which a bound and a range refuse, and a character of each width.
_REFUSED: list[tuple[str, dict[str, Any], str]] = [
    ("parse", {}, "76QZX\u00e9\u20ac\U0001f600"),
    ("parse", {}, "7654321QZX"),
    ("parse", {}, "7654321e"),
    ("parse", {}, "QZX"),
    ("parse", {}, "\ud800QZX"),
    # Refused at the character itself, each of a kind that a message might write another way.
    ("parse", {}, "1\u00e9"),
    ("parse", {}, "1\u20ac"),
    ("parse", {}, "1\U0001f600"),
    ("parse", {}, "1\ud800"),
    ("parse", {}, "1\u202e"),
    ("parse", {}, "\u0661"),
    ("parse_int", {}, "1$"),
    ("parse", {"max_length": 5}, "7654321QZX\u00e9"),
    ("parse", {"min_length": 20}, "7654321QZX"),
    ("parse_int", {}, "7654321.5"),
    ("parse_int", {}, "7654321e3"),
    ("parse_int", {"allow_special_values": True}, ".nan"),
    ("parse_int64", {}, "76543210000000000000000"),
    ("parse_int", {}, "1e5000"),
    ("parse_decimal", {}, "7654321e6140"),
    ("parse_decimal", {"allow_special_values": True}, "-.inf"),
    ("parse_float", {}, "7654321QZX"),
    ("parse_float32", {}, "7654321e999"),
    ("parse_rational", {}, "7654321/QZX"),
    ("parse_complex", {}, "7654321+QZX"),
    ("scan", {}, "QZX"),
]
_BOUNDED: list[dict[str, Any]] = [
    {"min": 7654322},
    {"exclusive_min": 7654321},
    {"max": 7654320},
    {"exclusive_max": 7654321},
    {"multiple_of": 7654322},
]


def _refusals() -> list[tuple[str, NumberParserError]]:
    found: list[tuple[str, NumberParserError]] = []
    for name, options, text in _REFUSED:
        read: Any
        if name in {"parse", "scan", "parse_rational", "parse_complex"}:
            read = getattr(NumberGrammar(**options), name)
        else:
            read = getattr(NumberParser(NumberGrammar(**options), refuse_overflow=True), name)
        with pytest.raises(NumberParserError) as caught:
            read(text)
        found.append((text, caught.value))
    for bounds in _BOUNDED:
        with pytest.raises(NumberParserError) as caught:
            NumberParser(**bounds).parse_int("7654321")
        found.append(("7654321", caught.value))
    return found


def test_a_refusal_holds_nothing_of_the_text() -> None:
    refusals = _refusals()
    assert len(refusals) == len(_REFUSED) + len(_BOUNDED)
    for text, error in refusals:
        held = [str(error), repr(error), repr(error.args), repr(vars(error))]
        held += getattr(error, "__notes__", [])
        # A character of the text, written as itself, as an escape in either case, or by its name.
        pieces = {"QZX", "7654321", "Q", "Z", "$"}
        for character in {c for c in text if not c.isascii()}:
            code = ord(character)
            pieces |= {
                character,
                ascii(character)[1:-1],
                ascii(character)[1:-1].upper(),
                f"U+{code:04X}",
                f"U+{code:04x}",
                f"u{code:04x}",
                f"{code:#x}",
                f"{code:04X}",
            }
        for part in held:
            for piece in pieces:
                assert piece not in part, (text, piece, part)
        # No character quoted: the one apostrophe of "the parser's min" is a possessive.
        assert str(error).count("'") < 2, (text, str(error))
        assert '"' not in str(error), (text, str(error))
        assert error.__cause__ is None, text
        assert error.__context__ is None, text


@pytest.mark.parametrize(
    ("text", "bound", "index", "message"),
    [
        ("9223372036854775808", 2**63 - 1, 0, "the value at index 0 is outside the range"),
        ("-9223372036854775809", -(2**63), 0, "the value at index 0 is outside the range"),
        ("9" * 100, 2**63 - 1, 0, "the value at index 0 is outside the range"),
    ],
)
def test_a_value_past_an_int64_is_the_limit_range(
    text: str, bound: int, index: int, message: str
) -> None:
    for start in (0, 2):
        with pytest.raises(NumberLimitError) as caught:
            PARSER.parse_int64("xx" + text if start else text, start)
        error = caught.value
        assert (error.limit, error.bound, error.index) == ("RANGE", bound, index + start)
        assert str(error).startswith(message.replace("index 0", f"index {index + start}"))
        assert error.args == (str(error), "RANGE", bound, index + start)
        assert isinstance(error, NumberParserError)
        assert type(error) is NumberLimitError
    assert PARSER.parse_int64("9223372036854775807") == 2**63 - 1
    assert PARSER.parse_int64("-9223372036854775808") == -(2**63)


@pytest.mark.parametrize(
    ("read", "text"),
    [("parse_float", "1e999"), ("parse_float32", "1e40"), ("parse_float", "-1e999")],
)
def test_an_infinity_is_refused_as_the_constraint_refuse_overflow(read: str, text: str) -> None:
    refusing = NumberParser(refuse_overflow=True)
    for start in (0, 2):
        with pytest.raises(NumberConstraintError) as caught:
            getattr(refusing, read)("xx" + text if start else text, start)
        error = caught.value
        assert (error.constraint, error.bound) == ("REFUSE_OVERFLOW", None)
        assert str(error) == f"the value at index {start} rounds to an infinity"
        assert error.args == (str(error), "REFUSE_OVERFLOW", None)
        assert not hasattr(error, "index")
    assert math.isinf(getattr(NumberParser(WIDE), read)(text))
