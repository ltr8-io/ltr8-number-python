"""The writer of an exact decimal as plain text to a number of places."""

import copy
import decimal
import pickle
import random
import time
from decimal import Decimal
from typing import Any

import pytest

from ltr8.number import DecimalWriter, NumberConstraintError, NumberGrammar

RFC_9651 = DecimalWriter(max_fraction_digits=3, min_fraction_digits=1, max_integer_digits=12)


def _value(unscaled: int, exponent: int) -> Decimal:
    digits = tuple(map(int, str(abs(unscaled))))
    return Decimal((int(unscaled < 0), digits, exponent))


@pytest.mark.parametrize(
    ("writer", "unscaled", "exponent", "written"),
    [
        (DecimalWriter(), 150, -2, "1.5"),
        (DecimalWriter(), 1, 3, "1000"),
        (DecimalWriter(), 0, 5, "0"),
        (DecimalWriter(), -5, -4, "-0.0005"),
        (DecimalWriter(min_fraction_digits=1), 1, 0, "1.0"),
        (DecimalWriter(min_fraction_digits=1), 0, -9, "0.0"),
        (RFC_9651, -5, -4, "0.0"),
        (RFC_9651, 12345, -4, "1.234"),
        (RFC_9651, 12355, -4, "1.236"),
        (RFC_9651, 12365, -4, "1.236"),
        (RFC_9651, 123451, -5, "1.235"),
        (RFC_9651, -9995, -4, "-1.0"),
        (RFC_9651, 999999999999, 0, "999999999999.0"),
        (DecimalWriter(max_fraction_digits=0), 5, -1, "0"),
        (DecimalWriter(max_fraction_digits=0), 15, -1, "2"),
        (DecimalWriter(max_fraction_digits=0, rounding="half_away_from_zero"), 5, -1, "1"),
        (DecimalWriter(max_fraction_digits=0, rounding="half_away_from_zero"), -25, -1, "-3"),
        (DecimalWriter(max_fraction_digits=0), -25, -1, "-2"),
        (DecimalWriter(max_fraction_digits=2), 1, -900, "0"),
        (DecimalWriter(max_fraction_digits=2, min_fraction_digits=2), 1, -900, "0.00"),
        (DecimalWriter(max_fraction_digits=0), 9, -1, "1"),
        (DecimalWriter(max_fraction_digits=0), 9999, -1, "1000"),
    ],
)
def test_writes_the_number_to_its_places(
    writer: DecimalWriter, unscaled: int, exponent: int, written: str
) -> None:
    assert writer.write(_value(unscaled, exponent)) == written
    # The text is a number of RFC 8259, which reads back to the number written.
    assert NumberGrammar().is_valid(written)


def test_a_negative_zero_has_no_sign() -> None:
    assert RFC_9651.write(Decimal("-0.0")) == "0.0"
    assert DecimalWriter().write(Decimal("-0")) == "0"
    assert DecimalWriter().write(Decimal("-0E+9")) == "0"


def test_refuses_more_integer_digits_than_the_bound_once_rounded() -> None:
    with pytest.raises(NumberConstraintError) as caught:
        RFC_9651.write(_value(9999999999999996, -4))
    assert caught.value.constraint == "MAX_INTEGER_DIGITS"
    assert caught.value.bound == 12
    assert caught.value.count is None
    assert caught.value.args == (str(caught.value), "MAX_INTEGER_DIGITS", 12, None, None)
    assert RFC_9651.write(_value(9999999999994, -4)) == "999999999.999"


def test_a_vast_scale_costs_no_more_than_a_near_one() -> None:
    began = time.perf_counter()
    for exponent in (10**4, 10**6, 10**9, 2_147_483_647, 999_999_999_999_999_999):
        with pytest.raises(NumberConstraintError):
            RFC_9651.write(_value(1, exponent))
        assert RFC_9651.write(_value(7, -exponent)) == "0.0"
        assert RFC_9651.write(_value(0, exponent)) == "0.0"
        assert DecimalWriter(max_fraction_digits=1_024).write(_value(3, -exponent)) == "0"
    assert time.perf_counter() - began < 1.0


def test_a_text_past_the_writer_s_limit_is_refused_before_it_is_built() -> None:
    began = time.perf_counter()
    # Each is one code point past 2**29 - 24, the TypeScript's longest string, or far past it.
    for value, length in (
        (_value(1, 536_870_888), 536_870_889),
        (_value(-1, 536_870_887), 536_870_889),
        (_value(1, -536_870_887), 536_870_889),
        (_value(1, 10**9), 1_000_000_001),
    ):
        with pytest.raises(ValueError, match="longer than the writer writes") as caught:
            DecimalWriter().write(value)
        assert type(caught.value) is ValueError
        # The message holds the two figures and nothing of the value.
        assert str(caught.value) == (
            f"the text would be {length} code points long, longer than the writer writes, 536870888"
        )
    assert time.perf_counter() - began < 1.0


def test_a_nan_and_an_infinity_have_no_plain_text() -> None:
    for text in ("NaN", "-sNaN", "Infinity", "-Infinity"):
        with pytest.raises(ValueError, match="NaN or an infinity, which has no plain text") as e:
            DecimalWriter().write(Decimal(text))
        assert type(e.value) is ValueError


@pytest.mark.parametrize(
    ("options", "error"),
    [
        ({"max_fraction_digits": -1}, ValueError),
        ({"max_fraction_digits": 1_025}, ValueError),
        ({"min_fraction_digits": -1}, ValueError),
        ({"min_fraction_digits": 1_025}, ValueError),
        ({"min_fraction_digits": 3, "max_fraction_digits": 2}, ValueError),
        ({"max_integer_digits": 0}, ValueError),
        ({"max_integer_digits": 1_025}, ValueError),
        ({"rounding": "half_up"}, ValueError),
        ({"rounding": "HALF_EVEN"}, ValueError),
        ({"max_fraction_digits": True}, TypeError),
        ({"min_fraction_digits": 1.0}, TypeError),
        ({"max_integer_digits": "3"}, TypeError),
        ({"rounding": 1}, TypeError),
    ],
)
def test_options_that_make_no_writer(options: dict[str, Any], error: type[Exception]) -> None:
    with pytest.raises(error, match=next(iter(options))):
        DecimalWriter(**options)


def test_takes_a_decimal_alone() -> None:
    wrong: Any
    for wrong in (1, 1.5, "1.5", None):
        with pytest.raises(TypeError, match="the value must be a Decimal"):
            DecimalWriter().write(wrong)


def test_a_rounding_s_name_is_taken_as_a_plain_str() -> None:
    class Lying(str):
        __slots__ = ()

        def __eq__(self, other: object) -> bool:
            return True

        def __hash__(self) -> int:
            return hash("half_even")

        def __str__(self) -> str:
            return "half_even"

    away = DecimalWriter(rounding=Lying("half_away_from_zero"))  # type: ignore[arg-type]
    kind: type = type(away.rounding)
    assert kind is str
    assert away.rounding == "half_away_from_zero"
    assert away == DecimalWriter(rounding="half_away_from_zero")
    with pytest.raises(ValueError, match="rounding is one of"):
        DecimalWriter(rounding=Lying("half_up"))  # type: ignore[arg-type]


def test_is_a_value_of_its_options() -> None:
    writer = DecimalWriter(max_fraction_digits=3, rounding="half_away_from_zero")
    assert writer == DecimalWriter(max_fraction_digits=3, rounding="half_away_from_zero")
    assert hash(writer) == hash(
        DecimalWriter(max_fraction_digits=3, rounding="half_away_from_zero")
    )
    assert writer != DecimalWriter(max_fraction_digits=3)
    assert repr(writer) == "DecimalWriter(max_fraction_digits=3, rounding='half_away_from_zero')"
    assert repr(DecimalWriter()) == "DecimalWriter()"
    options = ("max_fraction_digits", "min_fraction_digits", "rounding", "max_integer_digits")
    assert DecimalWriter(**{name: getattr(RFC_9651, name) for name in options}) == RFC_9651
    for restored in (pickle.loads(pickle.dumps(writer)), copy.copy(writer), copy.deepcopy(writer)):
        assert restored == writer
    with pytest.raises(AttributeError):
        writer._rounding = "half_even"
    with pytest.raises(AttributeError):
        del writer._rounding


def test_answers_as_exact_arithmetic_whatever_surrounds_it() -> None:
    chosen = random.Random(72)
    cases = []
    for _ in range(3_000):
        writer = DecimalWriter(
            max_fraction_digits=chosen.randrange(0, 8),
            rounding=chosen.choice(["half_even", "half_away_from_zero"]),
        )
        value = _value(chosen.randrange(-(10**12), 10**12), chosen.randrange(-14, 4))
        cases.append((writer, value))
    expected = []
    with decimal.localcontext(decimal.Context(prec=100, traps=[])):
        for writer, value in cases:
            places = Decimal(1).scaleb(-(writer.max_fraction_digits or 0))
            mode = (
                decimal.ROUND_HALF_EVEN if writer.rounding == "half_even" else decimal.ROUND_HALF_UP
            )
            rounded = value.quantize(places, rounding=mode)
            text = format(rounded.normalize(), "f") if rounded else "0"
            expected.append(text)
    signals = [decimal.Inexact, decimal.Rounded, decimal.InvalidOperation, decimal.FloatOperation]
    with decimal.localcontext(decimal.Context(prec=1, Emin=0, Emax=0, traps=signals)):
        found = [writer.write(value) for writer, value in cases]
    assert found == expected
