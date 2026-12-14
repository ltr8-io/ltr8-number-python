"""The options of a grammar and of a parser: what is refused, and what Python asks of the two."""

import copy
import pickle
import sys
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from ltr8.number import NumberConstraintError, NumberGrammar, NumberParser, NumberSyntaxError

SWITCHES = (
    "allow_plus_sign",
    "allow_leading_point",
    "allow_separators",
    "allow_radix_prefixes",
    "allow_special_values",
)
BOUNDS = ("min", "exclusive_min", "max", "exclusive_max", "multiple_of")

ANY_GRAMMAR: Any = NumberGrammar
ANY_PARSER: Any = NumberParser


@pytest.mark.parametrize("wrong", [1, 0, "yes", None])
def test_a_switch_is_a_bool(wrong: object) -> None:
    for name in SWITCHES:
        with pytest.raises(TypeError, match=f"{name} must be a bool"):
            ANY_GRAMMAR(**{name: wrong})
    for name in ("allow_integral_decimals", "refuse_overflow"):
        with pytest.raises(TypeError, match=f"{name} must be a bool"):
            ANY_PARSER(**{name: wrong})


@pytest.mark.parametrize("wrong", [8.0, "8", None, True, Decimal(8)])
def test_a_length_is_an_int(wrong: object) -> None:
    for name in ("min_length", "max_length"):
        with pytest.raises(TypeError, match=f"{name} must be an int"):
            ANY_GRAMMAR(**{name: wrong})


def test_the_lengths_admit_some_text() -> None:
    for options in (
        {"max_length": 0},
        {"max_length": 1_025},
        {"max_length": -1},
        {"min_length": -1},
        {"min_length": 129},
        {"min_length": 6, "max_length": 5},
    ):
        with pytest.raises(ValueError, match="_length must"):
            ANY_GRAMMAR(**options)
    assert NumberGrammar(min_length=128).is_valid("1" * 128)
    assert NumberGrammar(max_length=1_024).is_valid("1" * 1_024)
    assert not NumberGrammar(max_length=1_024).is_valid("1" * 1_025)
    assert not NumberGrammar().is_valid("1" * 129)


@pytest.mark.parametrize("wrong", [0.5, 1.0, True, "1", Fraction(1, 2), float("nan")])
def test_a_bound_is_an_int_or_a_decimal(wrong: object) -> None:
    for name in BOUNDS:
        with pytest.raises(TypeError, match=f"{name} must be an int or a Decimal, not "):
            ANY_PARSER(**{name: wrong})


@pytest.mark.parametrize(
    "wrong",
    [
        Decimal("nan"),
        Decimal("snan"),
        Decimal("inf"),
        Decimal("1e8193"),
        Decimal("1e-8193"),
        Decimal("1" * 1_025),
        10**1_024,
    ],
)
def test_a_bound_is_finite_and_of_a_size(wrong: int | Decimal) -> None:
    for name in BOUNDS:
        with pytest.raises(ValueError, match=f"^{name} must "):
            ANY_PARSER(**{name: wrong})


def test_the_greatest_bounds_make_a_parser() -> None:
    greatest = 10**1_024 - 1
    for bound in (greatest, Decimal(greatest), Decimal("1e8192"), Decimal("1e-8192")):
        for name in BOUNDS:
            assert ANY_PARSER(**{name: bound})
    digits = 10**1_023 + 3
    parser = NumberParser(NumberGrammar(max_length=1_024), min=digits, multiple_of=digits)
    assert parser.parse_int(str(Decimal(digits))) == digits


@pytest.mark.parametrize(
    "options",
    [
        {"min": 1, "exclusive_min": 0},
        {"max": 1, "exclusive_max": 2},
        {"multiple_of": 0},
        {"multiple_of": Decimal("-0.1")},
        {"min": 2, "max": 1},
        {"min": 1, "exclusive_max": 1},
        {"exclusive_min": 1, "max": Decimal("1.0")},
        {"min": 11, "max": 19, "multiple_of": 10},
        {"exclusive_min": 10, "exclusive_max": 20, "multiple_of": 10},
        {"min": Decimal("-0.9"), "max": Decimal("-0.1"), "multiple_of": 1},
    ],
)
def test_options_that_no_value_meets_make_no_parser(options: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"must be|both"):
        NumberParser(**options)


def test_options_that_one_value_meets_make_a_parser() -> None:
    for options, only in (
        ({"min": 10, "exclusive_max": 20, "multiple_of": 10}, "10"),
        ({"exclusive_min": -20, "max": -10, "multiple_of": 10}, "-10"),
        ({"min": Decimal("-0.9"), "max": Decimal("0.1"), "multiple_of": 1}, "0"),
        ({"min": 5, "max": Decimal("5.0")}, "5"),
    ):
        parser = ANY_PARSER(**options)
        assert [n for n in range(-40, 40) if parser.try_parse_int(str(n)) is not None] == [
            int(only)
        ]


def test_a_step_is_judged_in_integers() -> None:
    parser = NumberParser(multiple_of=Decimal("0.1"))
    # Decimal rounds its quotient to the context's 28 digits, and a float is no tenth.
    text = "1234567890123456789012345678901234567890.3"
    assert parser.parse_decimal(text) == Decimal(text)
    assert parser.parse_float("0.3") == 0.3
    with pytest.raises(NumberConstraintError):
        parser.parse_decimal("1234567890123456789012345678901234567890.35")


def test_a_bound_judges_the_text_and_not_the_float() -> None:
    parser = NumberParser(max=Decimal("0.3"))
    assert parser.parse_float("0.3") == float("0.30000000000000001")
    with pytest.raises(NumberConstraintError):
        parser.parse_float("0.30000000000000001")


@pytest.mark.parametrize("wrong", [b"1", 1, None, ["1"], bytearray(b"1")])
def test_a_text_is_a_str(wrong: Any) -> None:
    grammar, parser = NumberGrammar(), NumberParser()
    for value in (grammar, parser):
        for name in dir(value):
            if not name.startswith("_"):
                with pytest.raises(TypeError, match="the text must be a str"):
                    getattr(value, name)(wrong)


def test_a_grammar_is_a_grammar() -> None:
    with pytest.raises(TypeError, match="grammar must be a NumberGrammar, not dict"):
        ANY_PARSER({"max_length": 5})
    with pytest.raises(TypeError):
        ANY_GRAMMAR(True)
    with pytest.raises(TypeError):
        ANY_PARSER(NumberGrammar(), True)
    with pytest.raises(NumberSyntaxError):
        NumberParser().parse_int("+1")


GRAMMARS = [
    NumberGrammar(),
    *(ANY_GRAMMAR(**{name: True}) for name in SWITCHES),
    NumberGrammar(min_length=1),
    NumberGrammar(max_length=127),
]
PARSERS = [
    *map(NumberParser, GRAMMARS),
    NumberParser(allow_integral_decimals=True),
    NumberParser(refuse_overflow=True),
    *(ANY_PARSER(**{name: 1}) for name in BOUNDS),
    NumberParser(min=0),
]


def test_is_equal_to_one_of_the_same_options() -> None:
    assert len(set(GRAMMARS)) == len(GRAMMARS)
    assert len(set(PARSERS)) == len(PARSERS)
    assert NumberGrammar(allow_plus_sign=False, max_length=128) == NumberGrammar()
    assert NumberParser(min=1) == NumberParser(NumberGrammar(), min=Decimal("1.0"))
    assert hash(NumberParser(min=1)) == hash(NumberParser(min=Decimal("1.0")))
    assert NumberParser(allow_integral_decimals=True) != NumberParser(min=1)
    other: Any = "NumberGrammar()"
    assert GRAMMARS[0] != other
    assert PARSERS[0] != other


def test_shows_the_options_that_are_set() -> None:
    grammar = NumberGrammar(allow_separators=True, max_length=256)
    assert repr(NumberGrammar()) == "NumberGrammar()"
    assert repr(grammar) == "NumberGrammar(allow_separators=True, max_length=256)"
    parser = NumberParser(grammar, min=-1, max=Decimal("2.50"), refuse_overflow=True)
    assert repr(parser) == (
        "NumberParser(NumberGrammar(allow_separators=True, max_length=256),"
        " min=-1, max=Decimal('2.50'), refuse_overflow=True)"
    )


def test_shows_a_bound_that_the_process_would_not_write() -> None:
    digits = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(sys.int_info.str_digits_check_threshold)
    try:
        assert (
            repr(NumberParser(max=10**1_000))
            == f"NumberParser(NumberGrammar(), max=1{'0' * 1_000})"
        )
    finally:
        sys.set_int_max_str_digits(digits)


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_pickles_and_copies(protocol: int) -> None:
    grammar = NumberGrammar(allow_separators=True, max_length=3)
    values = [*GRAMMARS, *PARSERS, grammar.parse("1e3"), grammar.parse("1_0")]
    values += [grammar.parse_rational("1/2"), grammar.parse_complex("1i")]
    for value in values:
        for restored in (
            pickle.loads(pickle.dumps(value, protocol)),
            copy.copy(value),
            copy.deepcopy(value),
        ):
            assert restored == value
            assert repr(restored) == repr(value)
    # A form that is pickled keeps the length that its grammar admits.
    form: Any = pickle.loads(pickle.dumps(grammar.parse("1e3"), protocol))
    with pytest.raises(NumberConstraintError):
        form.to_decimal()


def test_cannot_be_changed() -> None:
    values: list[tuple[Any, str]] = [
        (GRAMMARS[0], "max_length"),
        (PARSERS[0], "min"),
        (GRAMMARS[0].parse("1"), "digits"),
        (GRAMMARS[0].parse("1.5"), "fraction"),
    ]
    for value, name in values:
        assert not hasattr(value, "__dict__")
        with pytest.raises(AttributeError):
            setattr(value, name, "2")
