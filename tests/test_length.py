"""A length is a count of code points, whatever the width of each in UTF-8 or UTF-16."""

import sys

import pytest

from ltr8.number import NumberConstraintError, NumberGrammar, NumberSyntaxError

# One character of each width in UTF-8, and a lone surrogate, which is one code point here.
CHARACTERS = {
    "one octet": "\x7f",
    "two octets": "é",
    "three octets": "€",
    "four octets": "\U0001f600",
    "a lone surrogate": "\ud800",
}


def _refusal(grammar: NumberGrammar, text: str, pos: int = 0, endpos: int = sys.maxsize) -> str:
    try:
        grammar.parse(text, pos, endpos)
    except NumberConstraintError as error:
        return error.constraint
    except NumberSyntaxError as error:
        return error.reason
    return "accepted"


@pytest.mark.parametrize("character", CHARACTERS.values(), ids=CHARACTERS)
def test_a_longest_text_is_not_refused_for_its_length(character: str) -> None:
    grammar = NumberGrammar(max_length=5)
    # Not a number, so it is refused where it is read, and not before.
    assert _refusal(grammar, character * 4) == "CHARACTER"
    assert _refusal(grammar, character * 5) == "CHARACTER"
    assert _refusal(grammar, character * 6) == "MAX_LENGTH"


@pytest.mark.parametrize("character", CHARACTERS.values(), ids=CHARACTERS)
def test_a_shortest_text_is_not_refused_for_its_length(character: str) -> None:
    grammar = NumberGrammar(min_length=5)
    assert _refusal(grammar, character * 4) == "MIN_LENGTH"
    assert _refusal(grammar, character * 5) == "CHARACTER"
    assert _refusal(grammar, character * 6) == "CHARACTER"


def test_a_number_of_the_default_length_is_read() -> None:
    grammar = NumberGrammar()
    assert _refusal(grammar, "1" * 128) == "accepted"
    assert _refusal(grammar, "1" * 129) == "MAX_LENGTH"
    # 128 two-octet characters are 256 octets, and 128 code points.
    assert _refusal(grammar, "é" * 128) == "CHARACTER"
    assert _refusal(grammar, "\U0001f600" * 129) == "MAX_LENGTH"


def test_the_upper_bound_is_in_code_points() -> None:
    grammar = NumberGrammar(max_length=1_024)
    assert _refusal(grammar, "\U0001f600" * 1_024) == "CHARACTER"
    assert _refusal(grammar, "\U0001f600" * 1_025) == "MAX_LENGTH"


def test_two_surrogates_are_two_code_points() -> None:
    # A high one and a low one that follow each other are not joined here, as they are in UTF-16.
    # Built by ``chr``, since a formatter may join the two escapes written in a literal.
    pair = chr(0xD83D) + chr(0xDE00)
    assert len(pair) == 2
    grammar = NumberGrammar(max_length=1)
    assert _refusal(grammar, chr(0xD83D)) == "CHARACTER"
    assert _refusal(grammar, pair) == "MAX_LENGTH"
    assert _refusal(NumberGrammar(min_length=2), pair) == "CHARACTER"


def test_a_range_is_counted_by_its_own_code_points() -> None:
    grammar = NumberGrammar(max_length=3)
    larger = "\U0001f600€é" * 10 + "123" + "\U0001f600" * 10
    start = 30
    assert larger[start : start + 3] == "123"
    assert _refusal(grammar, larger, start, start + 3) == "accepted"
    assert _refusal(grammar, larger, start - 1, start + 3) == "MAX_LENGTH"
    assert _refusal(grammar, larger, start, start + 4) == "MAX_LENGTH"
    assert _refusal(NumberGrammar(min_length=3), larger, start, start + 2) == "MIN_LENGTH"


def test_a_message_states_the_limit_in_code_points() -> None:
    with pytest.raises(NumberConstraintError, match=r"maximum length of 3 code points"):
        NumberGrammar(max_length=3).parse("1234")
    with pytest.raises(NumberConstraintError, match=r"minimum length of 3 code points"):
        NumberGrammar(min_length=3).parse("12")
