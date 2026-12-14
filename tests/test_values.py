"""The values that a form is, which no case of the suite states."""

import dataclasses
import math
import sys
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from ltr8.number import (
    BasedIntegerForm,
    Complex,
    ComplexForm,
    FloatForm,
    IntegerForm,
    NumberConstraintError,
    NumberGrammar,
    NumberParser,
    RationalForm,
    SpecialValueForm,
)

WIDE = NumberGrammar(
    allow_plus_sign=True,
    allow_leading_point=True,
    allow_separators=True,
    allow_radix_prefixes=True,
    allow_special_values=True,
)


def _decimal_of(text: str, grammar: NumberGrammar = WIDE) -> Decimal:
    form = grammar.parse(text)
    assert not isinstance(form, SpecialValueForm)
    return form.to_decimal()


def _same(decimal: Decimal, unscaled: int, exponent: int) -> bool:
    """Whether they are alike in their digits and their places, and not in their value alone."""
    digits = tuple(map(int, str(abs(unscaled))))
    return decimal.as_tuple() == (int(unscaled < 0), digits, exponent)


@pytest.mark.parametrize(
    ("text", "unscaled", "exponent"),
    [
        ("12", 12, 0),
        ("-1_2", -12, 0),
        ("-0", 0, 0),
        ("0xf_f", 255, 0),
        ("-0b10", -2, 0),
        ("1.50", 150, -2),
        ("-1_0.5_0", -1050, -2),
        (".5", 5, -1),
        ("+1E+3", 1, 3),
        ("0.05e-1", 5, -3),
        # A zero has no sign, and keeps its places and no power of ten above 0.
        ("-0.00", 0, -2),
        ("0e3", 0, 0),
        ("-0.00e1", 0, -1),
        ("0e700000000", 0, 0),
        ("1e127", 1, 127),
        ("1e-127", 1, -127),
    ],
)
def test_an_exact_decimal_is_as_written(text: str, unscaled: int, exponent: int) -> None:
    assert _same(_decimal_of(text), unscaled, exponent)
    assert _same(NumberParser(WIDE).parse_decimal(text), unscaled, exponent)


@pytest.mark.parametrize(
    "text", ["1e128", "1e-128", "0e-128", "-12e127", "1e-700000000", "0.1e129"]
)
def test_an_exact_decimal_is_held_to_the_digits_of_its_grammar(text: str) -> None:
    for read in (_decimal_of, NumberParser(WIDE).parse_decimal):
        with pytest.raises(NumberConstraintError) as caught:
            read(text)
        assert caught.value.constraint == "MAX_LENGTH"
        assert str(caught.value) == (
            "the value has more than 128 digits when it is written out with no exponent"
        )
    wide, narrow = NumberGrammar(max_length=1_024), NumberGrammar(max_length=12)
    if "700000000" not in text:
        assert _decimal_of(text, wide) == Decimal(text)
    with pytest.raises(NumberConstraintError):
        _decimal_of("1e12", narrow)
    assert _decimal_of("1e11", narrow) == Decimal("1e11")


def test_an_exact_decimal_is_written_as_text_that_reads_back() -> None:
    parser = NumberParser(NumberGrammar(max_length=1_024))
    for text in ("1.50", "1e3", "1e-7", "123e-10", "12345e20", "0.00", "-1e1023", "1e-1023", "0e3"):
        value = parser.parse_decimal(text)
        assert parser.parse_decimal(str(value)).as_tuple() == value.as_tuple()


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1", 1.0),
        ("-1_0", -10.0),
        ("0xf", 15.0),
        ("0.1", 0.1),
        ("+.5e1", 5.0),
        ("1e999", math.inf),
        ("-1e999", -math.inf),
        ("1e-400", 0.0),
        (".inf", math.inf),
        ("-.infinity", -math.inf),
        ("9007199254740993", 9007199254740992.0),
        ("0x20000000000003", 9007199254740996.0),
    ],
)
def test_the_nearest_float_of_a_form(text: str, value: float) -> None:
    assert WIDE.parse(text).to_float() == value


def test_the_nearest_float_of_a_form_past_the_greatest_and_of_a_zero() -> None:
    wide = NumberGrammar(max_length=1_024, allow_radix_prefixes=True)
    assert wide.parse("-" + "9" * 400).to_float() == -math.inf
    assert wide.parse("-0x" + "f" * 300).to_float() == -math.inf
    for text in ("-0", "-0x0", "-0.0", "-0e5", "-1e-400"):
        zero = wide.parse(text).to_float()
        assert zero == 0.0
        assert math.copysign(1.0, zero) == -1.0
    assert math.isnan(WIDE.parse(".nan").to_float())


def test_the_fraction_of_a_rational() -> None:
    def fraction(text: str) -> Fraction:
        return WIDE.parse_rational(text).to_fraction()

    assert fraction("-6/4") == Fraction(-3, 2)
    assert fraction("6/4") == fraction("3/2")
    assert (fraction("-0/5").numerator, fraction("-0/5").denominator) == (0, 1)
    assert fraction("1_0/2_0") == Fraction(1, 2)
    assert WIDE.parse_rational("6/4") != WIDE.parse_rational("3/2")


def test_the_complex_number_of_a_complex() -> None:
    def value(text: str, grammar: NumberGrammar = WIDE) -> Complex:
        return grammar.parse_complex(text).to_complex()

    assert value("3-4.50i") == Complex(Decimal(3), Decimal("-4.5"))
    assert _same(value("3-4.50i").imag, -450, -2)
    assert value("-1E-1+2_0e+1j") == Complex(Decimal("-0.1"), Decimal(200))
    assert value("-.5j") == Complex(Decimal(0), Decimal("-0.5"))
    assert _same(value("2i").real, 0, 0)
    assert _same(value("-0.0-0e5i").real, 0, -1)
    assert _same(value("-0.0-0e5i").imag, 0, 0)
    # Where either part has too many digits, the whole is refused.
    for text in ("1e128+1i", "1+1e128i", "1e-128i"):
        form = WIDE.parse_complex(text)
        with pytest.raises(NumberConstraintError) as caught:
            form.to_complex()
        assert caught.value.constraint == "MAX_LENGTH"
        assert value(text, NumberGrammar(max_length=129)) is not None


def test_a_form_holds_a_number_past_every_type_whole() -> None:
    form = NumberGrammar(max_length=1_024).parse("1.5e" + "9" * 1_000)
    assert isinstance(form, FloatForm)
    assert form.unscaled == 15
    assert form.scale == 1 - (10**1_000 - 1)


def test_a_form_of_many_digits_under_the_least_limit_on_them() -> None:
    wide = NumberGrammar(max_length=1_024, allow_radix_prefixes=True)
    numbers = [10**639, 10**640 - 1, 10**640, 10**1_000 + 7, 7 * 10**1_020]
    texts = [(str(number), f"0x{number:x}", f"{number}.5") for number in numbers]
    digits = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(sys.int_info.str_digits_check_threshold)
    try:
        for number, (decimal, hexadecimal, half) in zip(numbers, texts, strict=True):
            for text in (decimal, f"-{decimal}", hexadecimal, f"-{hexadecimal}"):
                form = wide.parse(text)
                assert isinstance(form, IntegerForm | BasedIntegerForm)
                assert abs(form.value) == number
                assert "".join(map(str, form.to_decimal().as_tuple().digits)) == decimal
                assert form.to_decimal().is_signed() == text.startswith("-")
            exact = wide.parse(half)
            assert isinstance(exact, FloatForm)
            assert exact.unscaled == number * 10 + 5
            assert "".join(map(str, exact.to_decimal().as_tuple().digits)) == f"{decimal}5"
            assert wide.parse_rational(f"{decimal}/7").to_fraction() == Fraction(number, 7)
    finally:
        sys.set_int_max_str_digits(digits)


def test_a_form_is_equal_to_one_written_alike() -> None:
    texts = ["1", "+1", "-1", "1_0", "10", "0x10", "0b10", "1.0", "1e0", "1.0e0", "1e+0"]
    forms = [WIDE.parse(text) for text in [*texts, ".inf", "-.inf", ".nan"]]
    assert len(set(forms)) == len(forms)
    assert [WIDE.parse(text) for text in texts] == forms[: len(texts)]
    assert WIDE.parse("1E5") == WIDE.parse("1e5")
    assert WIDE.parse_complex("2i") == WIDE.parse_complex("2j")


def test_a_form_shows_its_parts() -> None:
    assert repr(WIDE.parse("-1_0")) == "IntegerForm(sign='-', digits='1_0')"
    assert repr(WIDE.parse("0xff")) == "BasedIntegerForm(sign=None, radix=16, digits='ff')"
    assert repr(WIDE.parse("1.50e+3")) == (
        "FloatForm(sign=None, integer='1', fraction='50', exponent_sign='+', exponent='3',"
        " max_length=128)"
    )
    assert repr(WIDE.parse("-.infinity")) == "SpecialValueForm(sign='-', special='infinity')"
    assert repr(WIDE.parse_rational("1/2")) == (
        "RationalForm(sign=None, numerator='1', denominator='2')"
    )
    assert repr(WIDE.parse_complex("1-2i")) == (
        "ComplexForm(real_sign=None, real='1', imag_sign='-', imag='2', max_length=128)"
    )


def test_equal_forms_answer_alike() -> None:
    # One grammar's limit admits the digits of the value, and the other's does not.
    long = NumberGrammar(max_length=1_024)
    pairs: list[tuple[FloatForm | ComplexForm, FloatForm | ComplexForm]] = []
    for text in ("1e500", "1.5"):
        first, second = NumberGrammar().parse(text), long.parse(text)
        assert isinstance(first, FloatForm)
        assert isinstance(second, FloatForm)
        pairs.append((first, second))
    for text in ("1e500i", "2i"):
        pairs.append((NumberGrammar().parse_complex(text), long.parse_complex(text)))
    for short, wide in pairs:
        assert short != wide
        assert len({short, wide}) == 2
        assert (short.max_length, wide.max_length) == (128, 1_024)
    # A form with no such limit is the same one, whatever grammar read it.
    assert NumberGrammar().parse("12") == long.parse("12")
    assert NumberGrammar().parse_rational("1/2") == long.parse_rational("1/2")


def test_a_form_shows_every_field_that_it_has() -> None:
    forms: list[Any] = [WIDE.parse(text) for text in ("1", "0x1", "1.5", ".inf")]
    for form in [*forms, WIDE.parse_rational("1/2"), WIDE.parse_complex("1+2i")]:
        parts = dataclasses.asdict(form)
        assert not [name for name in parts if name.startswith("_")]
        shown = ", ".join(f"{name}={part!r}" for name, part in parts.items())
        assert repr(form) == f"{type(form).__name__}({shown})"


@pytest.mark.parametrize(
    "form_type",
    [BasedIntegerForm, ComplexForm, FloatForm, IntegerForm, RationalForm, SpecialValueForm],
)
def test_a_grammar_alone_makes_a_form(form_type: Any) -> None:
    message = f"^cannot create '{form_type.__name__}' instances: a NumberGrammar does$"
    for arguments, named in (((), {}), (("-", "1"), {}), ((), {"digits": "1"})):
        with pytest.raises(TypeError, match=message):
            form_type(*arguments, **named)


def test_a_type_checker_refuses_to_make_a_form() -> None:
    # ``mypy --strict`` reports an ignored error that is none, so each of these is one.
    with pytest.raises(TypeError):
        IntegerForm()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        IntegerForm("1")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        IntegerForm(digits="1")  # type: ignore[call-arg]
