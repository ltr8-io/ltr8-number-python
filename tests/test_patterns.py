"""
The two expressions of each format, held to each other under every setting of the switches: a
refusal's index is the length of the longest prefix of a text that some text of the format begins
with. The suite holds ``whole`` to the hub's grammar.
"""

import itertools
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
    for setting in itertools.product([False, True], repeat=5):
        whole, opening = make(Switches(*setting))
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
