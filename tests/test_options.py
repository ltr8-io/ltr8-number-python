"""The options of a grammar and of a format: what is refused, and what Python asks of the two."""

import copy
import pickle
import sys
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from ltr8.number import (
    DecimalFormat,
    FloatFormat,
    IntegerFormat,
    NumberConstraintError,
    NumberGrammar,
    NumberLimitError,
    NumberSyntaxError,
)

SWITCHES = (
    "allow_plus_sign",
    "allow_leading_point",
    "allow_separators",
    "allow_radix_prefixes",
    "allow_special_values",
    "allow_leading_zeros",
    "refuse_exponent",
)
BOUNDS = ("min", "exclusive_min", "max", "exclusive_max", "multiple_of")

ANY_GRAMMAR: Any = NumberGrammar
ANY_FORMAT: Any = IntegerFormat
ANY_FLOAT: Any = FloatFormat
ANY_DECIMAL: Any = DecimalFormat
FORMATS: tuple[Any, ...] = (IntegerFormat, DecimalFormat, FloatFormat)


@pytest.mark.parametrize("wrong", [1, 0, "yes", None])
def test_a_switch_is_a_bool(wrong: object) -> None:
    for name in SWITCHES:
        with pytest.raises(TypeError, match=f"{name} must be a bool"):
            ANY_GRAMMAR(**{name: wrong})
        for fmt in FORMATS:
            with pytest.raises(TypeError, match=f"{name} must be a bool"):
                fmt(**{name: wrong})
    with pytest.raises(TypeError, match="allow_integral_decimals must be a bool"):
        ANY_FORMAT(allow_integral_decimals=wrong)
    with pytest.raises(TypeError, match="refuse_overflow must be a bool"):
        ANY_FLOAT(refuse_overflow=wrong)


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
        for fmt in FORMATS:
            with pytest.raises(TypeError, match=f"{name} must be an int or a Decimal, not "):
                fmt(**{name: wrong})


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
        for fmt in FORMATS:
            with pytest.raises(ValueError, match=f"^{name} must "):
                fmt(**{name: wrong})


def test_the_greatest_bounds_make_a_format() -> None:
    greatest = 10**1_024 - 1
    for bound in (greatest, Decimal(greatest), Decimal("1e8192"), Decimal("1e-8192")):
        for name in BOUNDS:
            assert ANY_FORMAT(**{name: bound})
            assert ANY_DECIMAL(**{name: bound})
    digits = 10**1_023 + 3
    fmt = IntegerFormat(max_length=1_024, min=digits, multiple_of=digits)
    assert fmt.read(str(Decimal(digits))) == digits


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
def test_options_that_no_value_meets_make_no_format(options: dict[str, Any]) -> None:
    for fmt in FORMATS:
        with pytest.raises(ValueError, match=r"must be|both|leave no"):
            fmt(**options)


def test_options_that_one_value_meets_make_a_format() -> None:
    for options, only in (
        ({"min": 10, "exclusive_max": 20, "multiple_of": 10}, "10"),
        ({"exclusive_min": -20, "max": -10, "multiple_of": 10}, "-10"),
        ({"min": Decimal("-0.9"), "max": Decimal("0.1"), "multiple_of": 1}, "0"),
        ({"min": 5, "max": Decimal("5.0")}, "5"),
    ):
        fmt = ANY_FORMAT(**options)
        assert [n for n in range(-40, 40) if fmt.try_read(str(n)) is not None] == [int(only)]


def test_a_step_is_judged_in_integers() -> None:
    # Decimal rounds its quotient to the context's 28 digits, and a float is no tenth.
    text = "1234567890123456789012345678901234567890.3"
    assert DecimalFormat(multiple_of=Decimal("0.1")).read(text) == Decimal(text)
    # The step of a float judges the text's exact value.
    assert FloatFormat(multiple_of=Decimal("0.1")).read("0.3") == 0.3
    with pytest.raises(NumberConstraintError):
        DecimalFormat(multiple_of=Decimal("0.1")).read(
            "1234567890123456789012345678901234567890.35"
        )


def test_a_float_s_bound_is_rounded_to_the_width_and_judges_the_float() -> None:
    # 0.3 rounds to the float above three tenths, and so does 0.30000000000000001.
    fmt = FloatFormat(max=Decimal("0.3"))
    assert fmt.max == Decimal("0.3")
    assert fmt.read("0.30000000000000001") == 0.3
    with pytest.raises(NumberConstraintError) as caught:
        fmt.read("0.30000000000000005")
    assert caught.value.constraint == "MAX"
    # A decimal's bound judges the exact value.
    assert DecimalFormat(max=Decimal("0.3")).try_read("0.30000000000000001") is None
    # A bound that rounds to an infinity of the width makes no format, and one that is finite
    # there makes one.
    with pytest.raises(ValueError, match="max rounds to an infinity"):
        FloatFormat(width="binary32", max=Decimal("1e39"))
    assert FloatFormat(max=Decimal("1e39"))


@pytest.mark.parametrize("wrong", [b"1", 1, None, ["1"], bytearray(b"1")])
def test_a_text_is_a_str(wrong: Any) -> None:
    for value in (NumberGrammar(), *(fmt.STANDARD for fmt in FORMATS)):
        for name in dir(value):
            if name.startswith(("read", "try_read", "is_valid", "parse", "try_parse", "scan")):
                with pytest.raises(TypeError, match="the text must be a str"):
                    getattr(value, name)(wrong)


def test_an_option_is_given_by_name() -> None:
    with pytest.raises(TypeError):
        ANY_GRAMMAR(True)
    for fmt in FORMATS:
        with pytest.raises(TypeError):
            fmt(NumberGrammar())
    with pytest.raises(NumberSyntaxError):
        IntegerFormat.STANDARD.read("+1")


GRAMMARS = [
    NumberGrammar(),
    *(ANY_GRAMMAR(**{name: True}) for name in SWITCHES),
    NumberGrammar(min_length=1),
    NumberGrammar(max_length=127),
]
FORMAT_VALUES = [
    *(
        ANY_FORMAT(
            **{name: getattr(grammar, name) for name in (*SWITCHES, "min_length", "max_length")}
        )
        for grammar in GRAMMARS
    ),
    IntegerFormat(allow_integral_decimals=True),
    FloatFormat(refuse_overflow=True),
    FloatFormat(),
    DecimalFormat(),
    *(ANY_FORMAT(**{name: 1}) for name in BOUNDS),
    IntegerFormat(min=0),
]


def test_is_equal_to_one_of_the_same_options() -> None:
    assert len(set(GRAMMARS)) == len(GRAMMARS)
    assert len(set(FORMAT_VALUES)) == len(FORMAT_VALUES)
    assert NumberGrammar(allow_plus_sign=False, max_length=128) == NumberGrammar()
    assert IntegerFormat(min=1) == IntegerFormat(min=Decimal("1.0"))
    assert hash(IntegerFormat(min=1)) == hash(IntegerFormat(min=Decimal("1.0")))
    assert IntegerFormat(allow_integral_decimals=True) != IntegerFormat(min=1)
    assert IntegerFormat() != DecimalFormat()
    other: Any = "NumberGrammar()"
    assert GRAMMARS[0] != other
    assert FORMAT_VALUES[0] != other


def test_shows_the_options_that_are_set() -> None:
    grammar = NumberGrammar(allow_separators=True, max_length=256)
    assert repr(NumberGrammar()) == "NumberGrammar()"
    assert repr(grammar) == "NumberGrammar(allow_separators=True, max_length=256)"
    fmt = FloatFormat(
        allow_separators=True, max_length=256, min=-1, max=Decimal("2.50"), refuse_overflow=True
    )
    assert repr(fmt) == (
        "FloatFormat(allow_separators=True, max_length=256, refuse_overflow=True,"
        " min=-1, max=Decimal('2.50'))"
    )
    assert repr(IntegerFormat.STANDARD) == "IntegerFormat()"


def test_shows_a_bound_that_the_process_would_not_write() -> None:
    digits = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(sys.int_info.str_digits_check_threshold)
    try:
        assert repr(IntegerFormat(max=10**1_000)) == f"IntegerFormat(max=1{'0' * 1_000})"
    finally:
        sys.set_int_max_str_digits(digits)


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_pickles_and_copies(protocol: int) -> None:
    grammar = NumberGrammar(allow_separators=True, max_length=3)
    values = [*GRAMMARS, *FORMAT_VALUES, grammar.parse("1e3"), grammar.parse("1_0")]
    values += [grammar.parse_rational("1/2"), grammar.parse_complex("1i")]
    for value in values:
        for restored in (
            pickle.loads(pickle.dumps(value, protocol)),
            copy.copy(value),
            copy.deepcopy(value),
        ):
            assert restored == value
            assert repr(restored) == repr(value)
    form: Any = pickle.loads(pickle.dumps(NumberGrammar(max_length=8).parse("1e6145"), protocol))
    with pytest.raises(NumberLimitError):
        form.to_decimal()


def test_cannot_be_changed() -> None:
    values: list[tuple[Any, str]] = [
        (GRAMMARS[0], "max_length"),
        (FORMAT_VALUES[0], "min"),
        (GRAMMARS[0].parse("1"), "digits"),
        (GRAMMARS[0].parse("1.5"), "fraction"),
    ]
    for value, name in values:
        assert not hasattr(value, "__dict__")
        with pytest.raises(AttributeError):
            setattr(value, name, "2")
