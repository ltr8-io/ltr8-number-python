"""A read of a part of a larger text, whose ``pos`` and ``endpos`` are as ``re`` takes them."""

import re
import tracemalloc
from typing import Any

import pytest

from ltr8.number import NumberConstraintError, NumberGrammar, NumberParser, NumberSyntaxError

GRAMMAR = NumberGrammar()
PARSER = NumberParser()


def test_reads_a_part_by_place_or_by_name() -> None:
    document = "count: 1200;"
    assert PARSER.parse_int64(document, 7, 11) == 1200
    assert PARSER.parse_int64(document, pos=7, endpos=11) == 1200
    assert PARSER.parse_int64("= 1200", 2) == 1200
    assert PARSER.parse_int64("1200;", endpos=4) == 1200
    assert GRAMMAR.is_valid(document, 7, 11)
    assert not GRAMMAR.is_valid(document, 7)
    assert GRAMMAR.scan(document, 7) == 11
    assert GRAMMAR.scan(document, 7, 9) == 9


def test_holds_both_to_the_text_as_re_does() -> None:
    text = "12"
    pattern = re.compile("[0-9]+")
    for pos in range(-3, 5):
        for endpos in range(-3, 5):
            match = pattern.fullmatch(text, pos, endpos)
            form = GRAMMAR.try_parse(text, pos, endpos)
            assert (form is None) == (match is None), (pos, endpos)
            if match is not None:
                assert PARSER.parse_int(text, pos, endpos) == int(match[0])
            else:
                with pytest.raises(NumberSyntaxError) as caught:
                    GRAMMAR.parse(text, pos, endpos)
                assert (caught.value.reason, caught.value.index) == ("END", min(max(pos, 0), 2))


def test_holds_the_length_of_the_part_alone() -> None:
    document = "\u00e9" * 500 + "1" * 128 + "\u00e9"
    assert PARSER.parse_int(document, 500, 628) == int("1" * 128)
    for pos, endpos in ((499, 628), (500, 629)):
        with pytest.raises(NumberConstraintError) as caught:
            PARSER.parse_int(document, pos, endpos)
        assert caught.value.constraint == "max_length"


@pytest.mark.parametrize("wrong", ["1", 0.0, 3.0, None])
def test_takes_an_index_alone(wrong: Any) -> None:
    for read in (GRAMMAR.parse, GRAMMAR.scan, PARSER.parse_float, GRAMMAR.try_parse):
        with pytest.raises(TypeError):
            read("123", wrong)
        with pytest.raises(TypeError):
            read("123", 1, wrong)


def test_copies_nothing_of_the_rest() -> None:
    # A scan that copied would take a time that grows with the square of a document.
    document = "[" + "-12.5e3," * 200_000 + "\u00e9]"
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        pos = 1
        for _ in range(100):
            pos = GRAMMAR.scan(document, pos) + 1
            assert GRAMMAR.try_scan(document, pos - 1) is None
            PARSER.parse_float(document, pos, pos + 7)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert pos == 801
    assert peak < 20_000
