"""
The options of the grammar that the pinned suite holds no case of, by the tables of the hub's
README: leading zeros, no exponent, the bounds on digits, a denominator of zeros, a real alone, and
a special value refused for what it is.
"""

from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from ltr8.number import (
    Complex,
    ComplexFormat,
    FloatFormat,
    IntegerFormat,
    NumberGrammar,
    NumberSyntaxError,
    RationalFormat,
)

Answer = tuple[str, int] | int | None
ANY_GRAMMAR: Any = NumberGrammar


def _scan(grammar: NumberGrammar, text: str) -> Answer:
    """Where a scan ends, or the reason and index it is refused for."""
    try:
        return grammar.scan(text)
    except NumberSyntaxError as error:
        return error.reason, error.index


def _parse(grammar: NumberGrammar, text: str) -> Answer:
    """None where the text is a number, or the reason and index it is refused for."""
    try:
        grammar.parse(text)
    except NumberSyntaxError as error:
        return error.reason, error.index
    return None


C = "CHARACTER"
E = "END"


# The hub's table of a scan and then a read, under neither switch, leading zeros, no exponent and
# both.
@pytest.mark.parametrize(
    ("text", "neither", "zeros_on", "plain_on", "both"),
    [
        ("042", (1, (C, 1)), (3, None), (1, (C, 1)), (3, None)),
        ("00", (1, (C, 1)), (2, None), (1, (C, 1)), (2, None)),
        ("-007.50", (2, (C, 2)), (7, None), (2, (C, 2)), (7, None)),
        ("1e5", (3, None), (3, None), (1, (C, 1)), (1, (C, 1))),
        ("0e0", (3, None), (3, None), (1, (C, 1)), (1, (C, 1))),
        ("1.5e", ((E, 4), (E, 4)), ((E, 4), (E, 4)), (3, (C, 3)), (3, (C, 3))),
        ("-", ((E, 1), (E, 1)), ((E, 1), (E, 1)), ((E, 1), (E, 1)), ((E, 1), (E, 1))),
        ("1.", ((E, 2), (E, 2)), ((E, 2), (E, 2)), ((E, 2), (E, 2)), ((E, 2), (E, 2))),
    ],
)
def test_leading_zeros_and_no_exponent(
    text: str,
    neither: tuple[Answer, Answer],
    zeros_on: tuple[Answer, Answer],
    plain_on: tuple[Answer, Answer],
    both: tuple[Answer, Answer],
) -> None:
    settings = [(False, False), (True, False), (False, True), (True, True)]
    answers = [neither, zeros_on, plain_on, both]
    for (zeros, plain), (scanned, parsed) in zip(settings, answers, strict=True):
        grammar = NumberGrammar(allow_leading_zeros=zeros, refuse_exponent=plain)
        assert _scan(grammar, text) == scanned, (text, zeros, plain)
        assert _parse(grammar, text) == parsed, (text, zeros, plain)


def test_a_leading_zero_is_read_in_decimal_and_a_prefix_stands_alone() -> None:
    grammar = NumberGrammar(allow_leading_zeros=True, allow_radix_prefixes=True)
    assert IntegerFormat(allow_leading_zeros=True).read("042") == 42
    for text, index in (("00x1F", 2), ("00b1", 2), ("00o7", 2), ("-00x1F", 3)):
        assert _parse(grammar, text) == (C, index)
    with_separators = NumberGrammar(allow_leading_zeros=True, allow_separators=True)
    assert IntegerFormat(allow_leading_zeros=True, allow_separators=True).read("0_42") == 42
    assert _parse(with_separators, "_00") == (C, 0)
    assert _parse(with_separators, "00_") == (E, 3)
    # A hexadecimal float's exponent is no exponent, and its digit e is none either.
    fmt = FloatFormat(refuse_exponent=True)
    assert fmt.read_hex_float("0x1p3") == 8.0
    assert fmt.read_hex_float("0x1e3p0") == 483.0
    assert NumberGrammar(refuse_exponent=True, allow_radix_prefixes=True).parse("0x1e5")
    with pytest.raises(NumberSyntaxError) as caught:
        FloatFormat(refuse_exponent=True, refuse_overflow=True).read("1e999")
    assert (caught.value.reason, caught.value.index) == (C, 1)


# RFC 9651's grammar, and the hub's table of it.
RFC_9651 = NumberGrammar(
    allow_leading_zeros=True,
    refuse_exponent=True,
    max_integer_digits=15,
    max_decimal_integer_digits=12,
    max_fraction_digits=3,
)


@pytest.mark.parametrize(
    ("text", "scanned", "parsed"),
    [
        ("123456789012345", 15, None),
        ("1234567890123456", (C, 15), (C, 15)),
        ("0000000000000001", (C, 15), (C, 15)),
        ("-000000000000001", 16, None),
        ("1234567890123456, 1", (C, 15), (C, 15)),
        ("123456789012.123", 16, None),
        ("1234567890123.0", (C, 13), (C, 13)),
        ("1234567890123.", (C, 13), (C, 13)),
        ("1.1234", (C, 5), (C, 5)),
        ("-1.1234", (C, 6), (C, 6)),
        ("1.230", 5, None),
        ("1.", (E, 2), (E, 2)),
        ("1..4", (C, 2), (C, 2)),
        ("- 42", (C, 1), (C, 1)),
        ("1.5.4", 3, (C, 3)),
    ],
)
def test_the_bounds_on_digits_of_rfc_9651(text: str, scanned: Answer, parsed: Answer) -> None:
    assert _scan(RFC_9651, text) == scanned
    assert _parse(RFC_9651, text) == parsed


@pytest.mark.parametrize(
    ("options", "text", "answer"),
    [
        ({"max_integer_digits": 3}, "1234", (C, 3)),
        ({"max_integer_digits": 3, "allow_separators": True}, "123_4", (C, 3)),
        ({"max_integer_digits": 3, "allow_separators": True}, "1_234", (C, 4)),
        ({"max_integer_digits": 3, "max_decimal_integer_digits": 2}, "123.5", (C, 3)),
        ({"max_integer_digits": 3, "max_decimal_integer_digits": 2}, "123e5", (C, 3)),
        ({"max_integer_digits": 4, "max_decimal_integer_digits": 2}, "1234", None),
        ({"max_decimal_integer_digits": 2}, "1234", None),
        ({"max_integer_digits": 2}, "123.5", (C, 2)),
        ({"max_fraction_digits": 3}, "1.2340", (C, 5)),
        ({"max_fraction_digits": 1, "allow_leading_point": True}, ".5", None),
        ({"max_integer_digits": 1, "allow_leading_point": True}, ".55", None),
        ({"max_integer_digits": 3, "allow_radix_prefixes": True}, "0x1234", None),
        ({"max_integer_digits": 3, "allow_special_values": True}, ".infinity", None),
    ],
)
def test_a_bound_on_digits_refuses_the_character_past_it(
    options: dict[str, Any], text: str, answer: Answer
) -> None:
    assert _parse(NumberGrammar(**options), text) == answer


def test_a_separator_counts_as_no_digit_of_a_run() -> None:
    grammar = NumberGrammar(
        allow_separators=True, max_decimal_integer_digits=2, max_fraction_digits=2
    )
    assert _parse(grammar, "1_2.3_4") is None
    assert grammar.scan("1_2.3_4") == 7
    assert _parse(grammar, "1_2.3_4_5") == (C, 7)


def test_the_bounds_on_digits_hold_no_rational_complex_or_hexadecimal_float() -> None:
    options: dict[str, Any] = {"max_integer_digits": 1, "max_fraction_digits": 1}
    assert RationalFormat(**options).read("123/456") == Fraction(123, 456)
    assert ComplexFormat(**options).read("123.45+678.9i").real == Decimal("123.45")
    assert FloatFormat(**options).read_hex_float("0x123.45p0") == float.fromhex("0x123.45p0")
    # A bound refuses a number past it; a complex reads it as a real alone.
    assert _parse(NumberGrammar(max_integer_digits=3), "1234") == (C, 3)
    assert ComplexFormat(max_integer_digits=3).is_valid("1234")


def test_a_decimal_bound_is_not_above_the_integer_bound() -> None:
    with pytest.raises(ValueError, match="max_decimal_integer_digits must not be above"):
        NumberGrammar(max_integer_digits=2, max_decimal_integer_digits=3)
    assert NumberGrammar(max_integer_digits=3, max_decimal_integer_digits=3)
    for name in ("max_integer_digits", "max_decimal_integer_digits", "max_fraction_digits"):
        for wrong in (0, 1_025, -1):
            with pytest.raises(ValueError, match=f"{name} must be from 1 to 1024"):
                ANY_GRAMMAR(**{name: wrong})
        for wrong_type in (True, 1.0, "3"):
            with pytest.raises(TypeError, match=f"{name} must be an int"):
                ANY_GRAMMAR(**{name: wrong_type})


@pytest.mark.parametrize(
    ("options", "text", "answer"),
    [
        ({}, "1/0", (C, 2)),
        ({}, "1/00", (C, 2)),
        ({}, "1/00x", (C, 2)),
        ({"allow_leading_zeros": True}, "1/0", (C, 2)),
        ({"allow_leading_zeros": True}, "1/00", (C, 2)),
        ({"allow_leading_zeros": True}, "1/00x", (C, 2)),
        ({"allow_leading_zeros": True}, "1/0e5", (C, 2)),
        ({"allow_leading_zeros": True, "allow_separators": True}, "1/0_0", (C, 2)),
        ({"allow_leading_zeros": True, "allow_separators": True}, "1/00_", (E, 5)),
        ({"allow_leading_zeros": True, "allow_separators": True}, "1/0__", (C, 4)),
        ({"allow_leading_zeros": True}, "1/00_", (C, 2)),
        ({"allow_separators": True}, "1/00_", (C, 2)),
        ({"allow_leading_zeros": True}, "1/02", None),
        ({"allow_leading_zeros": True}, "01/002", None),
        ({"allow_leading_zeros": True, "allow_separators": True}, "1/0_2", None),
    ],
)
def test_a_denominator_of_zeros_is_refused_at_its_start(
    options: dict[str, Any], text: str, answer: Answer
) -> None:
    grammar = NumberGrammar(**options)
    try:
        grammar.parse_rational(text)
        found: Answer = None
    except NumberSyntaxError as error:
        found = (error.reason, error.index)
    assert found == answer
    if answer is None:
        assert RationalFormat(**options).read_value(text, lambda n, d: (n, d))[1] == 2


@pytest.mark.parametrize(
    ("options", "text"),
    [
        ({}, "42"),
        ({}, "-3.14"),
        ({}, "1e5"),
        ({"allow_plus_sign": True}, "+1"),
        ({"allow_leading_point": True}, ".5"),
        ({"allow_separators": True}, "1_0"),
        ({"allow_leading_zeros": True}, "007"),
    ],
)
def test_a_real_alone_is_a_complex_number(options: dict[str, Any], text: str) -> None:
    fmt = ComplexFormat(**options)
    value = fmt.read(text)
    assert value.imag.as_tuple() == (0, (0,), 0)
    form = NumberGrammar(**options).parse_complex(text)
    assert (form.imag_sign, form.imag) == (None, None)
    assert form.real is not None


@pytest.mark.parametrize(
    ("text", "answer"),
    [("0x1F", (C, 1)), ("0x1p3", (C, 1)), ("1/2", (C, 1)), ("3+4", (E, 3)), ("3+", (E, 2))],
)
def test_no_other_real_is_a_complex_number(text: str, answer: Answer) -> None:
    with pytest.raises(NumberSyntaxError) as caught:
        ComplexFormat(allow_radix_prefixes=True).read(text)
    assert (caught.value.reason, caught.value.index) == answer


@pytest.mark.parametrize(
    ("options", "text", "answer"),
    [
        ({}, ".nan", ("NAN", 0)),
        ({}, ".inf", ("INFINITY", 0)),
        ({}, ".infinity", ("INFINITY", 0)),
        ({}, "-.inf", ("INFINITY", 0)),
        ({"allow_leading_point": True}, "-.inf", ("INFINITY", 0)),
        ({}, ".in", (C, 0)),
        ({}, ".infinit", (C, 0)),
        ({}, ".nann", (C, 0)),
        ({"allow_leading_point": True}, ".nanx", (C, 1)),
        ({}, "-.nan", (C, 1)),
        ({}, "+.inf", (C, 0)),
        ({"allow_plus_sign": True}, "+.inf", ("INFINITY", 0)),
        ({}, ".NaN", (C, 0)),
        ({}, ".INF", (C, 0)),
    ],
)
def test_a_special_value_the_switch_leaves_out_is_refused_for_what_it_is(
    options: dict[str, Any], text: str, answer: Answer
) -> None:
    assert _parse(NumberGrammar(**options), text) == answer
    with pytest.raises(NumberSyntaxError) as caught:
        IntegerFormat(**options).read(text)
    assert (caught.value.reason, caught.value.index) == answer
    # From a range of a larger text, at the range's start.
    if answer[0] != C:
        with pytest.raises(NumberSyntaxError) as ranged:
            NumberGrammar(**options).parse(f"[{text}]", 1, 1 + len(text))
        assert (ranged.value.reason, ranged.value.index) == (answer[0], 1)


def test_a_form_of_its_own_names_a_special_value_whole() -> None:
    def refused(read: Any, text: str) -> tuple[str, int]:
        with pytest.raises(NumberSyntaxError) as caught:
            read(text)
        return caught.value.reason, caught.value.index

    assert refused(ComplexFormat().read, ".nan") == ("NAN", 0)
    assert refused(RationalFormat().read, "-.inf") == ("INFINITY", 0)
    assert refused(FloatFormat().read_hex_float, ".infinity") == ("INFINITY", 0)
    assert refused(ComplexFormat(allow_leading_point=True).read, ".inf") == ("INFINITY", 0)
    assert refused(ComplexFormat(allow_special_values=True).read, ".nan") == ("SPECIAL_VALUE", 0)
    wide = FloatFormat(width="binary32", allow_special_values=True)
    assert refused(wide.read_hex_float, ".inf") == ("SPECIAL_VALUE", 0)
    assert refused(ComplexFormat().read, ".inf+1i") == (C, 0)
    assert refused(FloatFormat(min=0).read_hex_float, ".nan") == ("NAN", 0)
    # A scan with the switch off refuses what it would end after with it on.
    assert _scan(NumberGrammar(), ".inf_") == ("INFINITY", 0)


def test_both_spellings_of_positive_infinity_are_read() -> None:
    fmt = FloatFormat(allow_special_values=True, allow_plus_sign=True)
    assert fmt.read(".inf") == fmt.read("+.inf") == float("inf")
    assert FloatFormat(allow_special_values=True).write(float("inf")) == ".inf"
    assert ComplexFormat().read("1e5") == Complex(Decimal("1e5"), Decimal(0))
