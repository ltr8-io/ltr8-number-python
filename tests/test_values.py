"""The values that a form is, which no case of the suite states."""

import contextlib
import dataclasses
import math
import sys
import time
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from ltr8.number import (
    BasedIntegerForm,
    Complex,
    ComplexForm,
    DecimalFormat,
    FloatForm,
    IntegerForm,
    IntegerFormat,
    NumberConstraintError,
    NumberGrammar,
    NumberLimitError,
    NumberSyntaxError,
    RationalForm,
    SpecialValueForm,
)

SWITCHES: dict[str, Any] = {
    "allow_plus_sign": True,
    "allow_leading_point": True,
    "allow_separators": True,
    "allow_radix_prefixes": True,
    "allow_special_values": True,
}
WIDE = NumberGrammar(**SWITCHES)
WIDE_DECIMAL = DecimalFormat(**SWITCHES)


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
    assert _same(WIDE_DECIMAL.read(text), unscaled, exponent)


@pytest.mark.parametrize(
    "text",
    [
        "1e6145",
        "-1e6145",
        "10e6144",
        "0.1e6146",
        "1e-6177",
        "0.1e-6176",
        "1e-700000000",
        "1e700000000",
        "1e9007199254740993",
        "1e-9007199254740993",
    ],
)
def test_an_exact_decimal_is_held_to_decimal128s_exponent(text: str) -> None:
    for read in (_decimal_of, WIDE_DECIMAL.read):
        with pytest.raises(NumberLimitError) as caught:
            read(text)
        assert caught.value.limit == "EXPONENT"
        assert caught.value.bound == (-6_176 if "e-" in text else 6_144)
        assert caught.value.index is None
        assert (
            str(caught.value)
            == "the exponent of the value is outside the range of decimal128, -6176 to 6144"
        )
        assert caught.value.args == (str(caught.value), "EXPONENT", caught.value.bound, None)


@pytest.mark.parametrize(
    ("text", "unscaled", "exponent"),
    [
        ("1e6144", 1, 6144),
        ("-9.99e6144", -999, 6142),
        ("10e6143", 10, 6143),
        ("1e-6176", 1, -6176),
        ("0.1e-6175", 1, -6176),
        ("1e200", 1, 200),
        ("1e1024", 1, 1_024),
        ("1e4932", 1, 4_932),
        ("1e-128", 1, -128),
        ("12e127", 12, 127),
        ("9" * 40 + "e-6215", int("9" * 40), -6215),
        # A zero is read whatever its exponent, its places held to 0 to 6,176.
        ("0e-6176", 0, -6176),
        ("0e-6177", 0, -6176),
        ("-0.00e-9999", 0, -6176),
        ("0e1000000000", 0, 0),
        ("0e-1000000000", 0, -6176),
    ],
)
def test_an_exact_decimal_is_read_within_decimal128s_exponent(
    text: str, unscaled: int, exponent: int
) -> None:
    assert _same(_decimal_of(text), unscaled, exponent)
    assert _same(WIDE_DECIMAL.read(text), unscaled, exponent)
    # The limit on the text does not move it.
    assert _same(_decimal_of(text, NumberGrammar(allow_leading_point=True)), unscaled, exponent)


def test_an_integer_keeps_its_limit_on_its_digits() -> None:
    fmt = IntegerFormat(allow_integral_decimals=True)
    assert fmt.read("1e127") == 10**127
    for text in ("1e128", "1e6145", "1e700000000"):
        with pytest.raises(NumberConstraintError) as caught:
            fmt.read(text)
        assert caught.value.constraint == "MAX_LENGTH"
    assert IntegerFormat(max_length=12, allow_integral_decimals=True).read("1e11") == 10**11


def test_a_far_exponent_costs_no_more_than_a_near_one() -> None:
    # A value built from 1e1000000000 would have a billion places written out; none is made.
    began = time.perf_counter()
    for _ in range(2_000):
        for text in ("1e1000000000", "1e-1000000000", "1e" + "9" * 500, "0e-" + "9" * 500):
            with contextlib.suppress(NumberConstraintError, NumberLimitError):
                WIDE_DECIMAL.read(text)
    assert time.perf_counter() - began < 2.0


def test_an_exact_decimal_is_written_as_text_that_reads_back() -> None:
    fmt = DecimalFormat(max_length=1_024)
    for text in ("1.50", "1e3", "1e-7", "123e-10", "12345e20", "0.00", "-1e1023", "1e-1023", "0e3"):
        value = fmt.read(text)
        assert fmt.read(str(value)).as_tuple() == value.as_tuple()
        assert fmt.read(fmt.write(value)).as_tuple() == value.as_tuple()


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
    # Where either part is outside decimal128's exponents, the whole is refused.
    for text in ("1e6145+1i", "1+1e6145i", "1e-6177i"):
        form = WIDE.parse_complex(text)
        with pytest.raises(NumberLimitError) as caught:
            form.to_complex()
        assert caught.value.limit == "EXPONENT"
    assert value("1e128+1e-128i") == Complex(Decimal("1e128"), Decimal("1e-128"))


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
        "FloatForm(sign=None, integer='1', fraction='50', exponent_sign='+', exponent='3')"
    )
    assert repr(WIDE.parse("-.infinity")) == "SpecialValueForm(sign='-', special='infinity')"
    assert repr(WIDE.parse_rational("1/2")) == (
        "RationalForm(sign=None, numerator='1', denominator='2')"
    )
    assert repr(WIDE.parse_complex("1-2i")) == (
        "ComplexForm(real_sign=None, real='1', imag_sign='-', imag='2')"
    )


def test_equal_forms_answer_alike() -> None:
    # A form holds no limit of its grammar, so one text is one form whatever grammar read it.
    long = NumberGrammar(max_length=1_024)
    for text in ("1e500", "1.5"):
        first, second = NumberGrammar().parse(text), long.parse(text)
        assert first == second
        assert len({first, second}) == 1
    for text in ("1e500i", "2i"):
        complex_form = NumberGrammar().parse_complex(text)
        assert complex_form == long.parse_complex(text)
        assert len({complex_form, long.parse_complex(text)}) == 1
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


@pytest.mark.parametrize(
    ("text", "index", "reason"), [("1e6145x", 6, "CHARACTER"), ("+1e6145", 0, "CHARACTER")]
)
def test_the_form_is_judged_before_the_exponent(text: str, index: int, reason: str) -> None:
    with pytest.raises(NumberSyntaxError) as caught:
        DecimalFormat.STANDARD.read(text)
    assert (caught.value.reason, caught.value.index) == (reason, index)
