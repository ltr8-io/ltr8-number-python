"""
The two expressions of each format, held to each other under every setting of the switches: a
refusal's index is the length of the longest prefix of a text that some text of the format begins
with. The suite holds ``whole`` to the hub's grammar.
"""

import itertools
import re
import sys
import tracemalloc
from collections.abc import Callable

import pytest

from ltr8.number import NumberGrammar
from ltr8.number._patterns import (
    Format,
    Switches,
    complex_format,
    hex_float_format,
    number_format,
    rational_format,
)

# Every setting of the five switches with the two others off, and three settings of the five with
# each of the other three settings of the two: no character of these tests reads past a bound on
# digits, which the patterns do not hold.
_FIVE = list(itertools.product([False, True], repeat=5))
_SOME = [(False,) * 5, (True,) * 5, (False, False, True, False, False)]
SETTINGS = [
    *(Switches(*five) for five in _FIVE),
    *(
        Switches(*five, *two)
        for two in ((True, False), (False, True), (True, True))
        for five in _SOME
    ),
]

# What each format's characters are, and endings one of which completes any prefix of a text of it.
FORMATS: dict[str, tuple[Callable[[Switches], Format], str, list[str]]] = {
    "number": (number_format, "+-.01_exobfinaty", ["", "1", "nan", "an", "n", "inf", "nf", "f"]),
    "rational": (rational_format, "+-.01_/e", ["", "1", "/1", "1/1"]),
    "complex": (complex_format, "+-.01_ej", ["", "1", "j", "1j", "+1j"]),
    "hex-float": (hex_float_format, "+-.01_xpf", ["", "1", "p1", "1p1", "x1p1", "0x1p1"]),
}


@pytest.mark.parametrize("name", FORMATS)
def test_refuses_at_the_end_of_the_longest_prefix(name: str) -> None:
    make, characters, endings = FORMATS[name]
    texts = [
        "".join(text) for size in range(5) for text in itertools.product(characters, repeat=size)
    ]
    for setting in SETTINGS:
        whole, opening = make(setting)
        begins = {""}
        # A text is judged after every prefix of it, since the shorter texts come first.
        for text in texts:
            if text[:-1] in begins and any(whole.fullmatch(text + ending) for ending in endings):
                begins.add(text)
            found = opening.match(text)
            assert found is not None
            longest = next(n for n in range(len(text), -1, -1) if text[:n] in begins)
            assert found.end() == longest, (setting, text)


@pytest.mark.parametrize("word", ["-.inf", "+.infinity", ".infinity", ".nan"])
def test_refuses_a_special_value_at_each_place(word: str) -> None:
    grammar = NumberGrammar(allow_special_values=True, allow_plus_sign=True)
    opening = grammar._number.opening
    for size in range(len(word) + 1):
        for after in ("", "#", "n#"):
            found = opening.match(word[:size] + after)
            assert found is not None
            assert found.end() >= size
            if after == "#":
                assert found.end() == size


@pytest.mark.parametrize("unit", ["1", "1_", "1_2"])
def test_holds_nothing_for_each_character(unit: str) -> None:
    # A run that ``re`` could go back over would hold tens of bytes for each separator.
    grammar = NumberGrammar(allow_separators=True, allow_radix_prefixes=True)
    text = unit * 200_000 + "1"
    for number in (text, f"0.{text}", f"1e{text}", f"0x{text}", f"{text}."):
        tracemalloc.start()
        try:
            grammar.try_scan(number)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert peak < 20_000
    assert grammar.scan(text) == len(text)
    assert sys.getsizeof(text) > 200_000


# The texts that tell a possessive group from a plain one: each is a prefix and every text of an
# alphabet of that size at most. The characters that matter are a digit, a separator, a point, an
# exponent, a sign, and each format's own. A prefix puts the digits of a base, which a format that
# has no radix prefixes cannot read, and the texts of ``hex-float`` begin ``0x``.
SHORT: dict[str, list[tuple[str, str, int]]] = {
    "number": [
        ("", "1_.e+-", 5),
        ("0x", "1_f.", 5),
        ("0o", "1_7.", 5),
        ("0b", "1_0.", 5),
    ],
    "rational": [("", "1_./e+-", 5)],
    "complex": [("", "1_.ej+-", 5)],
    "hex-float": [("0x", "1_f.p+-", 5), ("", "1_.xpf+-", 4)],
}
# How many of the texts each format reads, over the 41 settings: a test that accepts none holds
# nothing.
ACCEPTED = {"number": 8289, "rational": 470, "complex": 3687, "hex-float": 2346}


def _plain(pattern: re.Pattern[str]) -> re.Pattern[str]:
    """The same pattern with no possessive repeat, which goes back as every other does."""
    return re.compile(pattern.pattern.replace("++", "+").replace("*+", "*"))


@pytest.mark.parametrize("name", FORMATS)
def test_a_pattern_with_a_possessive_repeat_matches_as_one_with_none_does(name: str) -> None:
    # CPython 3.11.0 to 3.11.4 has a fault in ``re``: a possessive group whose body fails at or
    # after a repeat does not go back, and ``(?:_[0-9]++)*+`` read ``1__`` as ending at its end and
    # ``1_.5`` as a number. The patterns are held to plain ones, on each Python, under every
    # setting of the switches. A plain pattern has the one answer the possessive one has, since the
    # next character settles every choice.
    make = FORMATS[name][0]
    texts = [
        prefix + "".join(text)
        for prefix, characters, size in SHORT[name]
        for length in range(size + 1)
        for text in itertools.product(characters, repeat=length)
    ]
    count = accepted = 0
    for setting in SETTINGS:
        whole, opening = make(setting)
        plain_whole, plain_opening = _plain(whole), _plain(opening)
        for text in texts:
            found, expected = whole.fullmatch(text), plain_whole.fullmatch(text)
            assert (found is None) == (expected is None), (setting, text)
            if found is not None and expected is not None:
                assert found.span() == expected.span()
                assert found.groupdict() == expected.groupdict(), (setting, text)
                accepted += 1
            begun, wanted = opening.match(text), plain_opening.match(text)
            assert begun is not None
            assert wanted is not None
            assert begun.end() == wanted.end(), (setting, text)
            count += 1
    assert count == len(SETTINGS) * len(texts)
    assert accepted == ACCEPTED[name]
    if name == "number":
        # The two that the fault gets wrong: a separator after a separator, and one before a point.
        whole, opening = make(Switches(False, False, True, False, False))
        assert whole.fullmatch("1_.5") is None
        assert whole.fullmatch("1_1.5") is not None
        for text, end in (("1__", 2), ("1_.5", 2), ("1_", 2)):
            found = opening.match(text)
            assert found is not None
            assert found.end() == end, text
