"""What a refusal carries: its type, its reason and index or its option, and its message."""

import copy
import gc
import pickle
import weakref
from decimal import Decimal
from typing import Any

import pytest

from ltr8.number import (
    NumberConstraintError,
    NumberError,
    NumberGrammar,
    NumberParser,
    NumberSyntaxError,
)

WIDE = NumberGrammar(allow_special_values=True)
PARSER = NumberParser(WIDE, refuse_overflow=True)


@pytest.mark.parametrize(
    ("read", "text", "reason", "index", "message"),
    [
        ("parse_float", "1.x", "CHARACTER", 2, "no number goes on with 'x' at index 2"),
        ("parse_float", "1\n", "CHARACTER", 1, r"no number goes on with '\n' at index 1"),
        ("parse_float", "1\u202e", "CHARACTER", 1, r"no number goes on with '\u202e' at index 1"),
        ("parse_float", "1\ud800", "CHARACTER", 1, r"no number goes on with '\ud800' at index 1"),
        # A digit of another script is no digit, to any read.
        ("parse_int", "\u0661", "CHARACTER", 0, r"no number goes on with '\u0661' at index 0"),
        ("parse_int", "1\u0661", "CHARACTER", 1, r"no number goes on with '\u0661' at index 1"),
        ("parse_float", "1.1\uff11", "CHARACTER", 3, r"no number goes on with '\uff11' at index 3"),
        ("parse_float", "1.", "END", 2, "the text ends at index 2, before the number is complete"),
        ("parse_float", "", "END", 0, "the text ends at index 0, before the number is complete"),
        ("parse_int", "1.0", "DECIMAL", 1, "a decimal, at index 1, where an integer is read"),
        ("parse_int64", "-1e3", "DECIMAL", 2, "a decimal, at index 2, where an integer is read"),
        (
            "parse_decimal",
            ".nan",
            "SPECIAL_VALUE",
            0,
            "a special value is neither an integer nor a decimal",
        ),
        (
            "parse_int64",
            "9223372036854775808",
            "RANGE",
            0,
            "the value is outside the range of a signed integer of 64 bits",
        ),
        ("parse_float", "1e999", "RANGE", 0, "the value rounds to an infinity"),
        ("parse_float32", "1e40", "RANGE", 0, "the value rounds to an infinity"),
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
    assert str(caught.value) == "the text is shorter than the minimum length of 2 in UTF-8 bytes"
    with pytest.raises(NumberConstraintError) as caught:
        grammar.parse("\u00e9\u00e9")
    assert caught.value.constraint == "MAX_LENGTH"
    assert str(caught.value) == "the text is longer than the maximum length of 3 in UTF-8 bytes"


def _errors() -> list[NumberError]:
    errors: list[NumberError] = []
    for text in ("1.x", "1" * 129):
        with pytest.raises(NumberError) as caught:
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
    def refusal() -> tuple[NumberError, weakref.ref[_Document]]:
        document = _Document("[1.x]")
        try:
            PARSER.parse_float(document, 1, 4)
        except NumberError as error:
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
def test_a_message_shows_the_character_of_a_str_subclass_and_not_its_own(read: str) -> None:
    with pytest.raises(NumberSyntaxError) as caught:
        getattr(PARSER, read)(_Odd("1$"))
    assert str(caught.value) == "no number goes on with '$' at index 1"
    # In a part of a larger text, whose index counts from the start of the text.
    with pytest.raises(NumberSyntaxError) as ranged:
        getattr(PARSER, read)(_Odd("[1$]"), 1, 3)
    assert str(ranged.value) == "no number goes on with '$' at index 2"
    with pytest.raises(NumberSyntaxError) as scanned:
        WIDE.scan(_Odd("1$"), 1)
    assert str(scanned.value) == "no number goes on with '$' at index 1"
