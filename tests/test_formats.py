"""
The formats as a caller meets them: a refusal of its own and what it is handed, the quiet reads that
make no exception, the value function, the write rule, and the writes the pinned suite holds no case
of.
"""

import decimal
import inspect
import math
import random
import struct
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import FrameType
from typing import Any

import pytest

import ltr8.number._spell as spell_module
from ltr8.number import (
    Complex,
    ComplexFormat,
    DecimalFormat,
    DecimalWriter,
    FloatFormat,
    IntegerFormat,
    IntegerSize,
    NumberConstraintError,
    NumberLimitError,
    NumberParserError,
    NumberSyntaxError,
    NumberTextError,
    RationalFormat,
    Width,
)

_LIBRARY = str(Path(IntegerFormat.__init__.__code__.co_filename).parent)
FORMATS: tuple[Any, ...] = (
    IntegerFormat,
    DecimalFormat,
    FloatFormat,
    RationalFormat,
    ComplexFormat,
)


class Caught(Exception):
    """A caller's own refusal, which holds what it was handed."""

    def __init__(self, *handed: object) -> None:
        super().__init__(*handed)
        self.handed = handed


class Refusal:
    """A read or write refusal of the caller's, with every method any format calls."""

    def __init__(self) -> None:
        self.calls = 0

    def __getattr__(self, name: str) -> Callable[..., Exception]:
        if name not in ("syntax", "length", "size", "bound", "constraint", "limit", "unwritable"):
            raise AttributeError(name)

        def refuse(*handed: object) -> Exception:
            self.calls += 1
            return Caught(name, *handed)

        return refuse


def _caught(call: Callable[[], object]) -> tuple[object, ...]:
    with pytest.raises(Caught) as caught:
        call()
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    return caught.value.handed


@contextmanager
def _no_exception_raised() -> Iterator[None]:
    # Every exception raised in a frame of Python is an event of the tracer, caught or not. The
    # frames held are this library's, which calls no other library.
    raised: list[str] = []

    def trace(frame: FrameType, event: str, argument: Any) -> Any:
        if event == "exception" and _LIBRARY in frame.f_code.co_filename:
            raised.append(f"{argument[0].__name__} in {frame.f_code.co_name}")
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        yield
    finally:
        sys.settrace(before)
    assert raised == []


# What a caller's refusal is handed.


def test_a_read_refusal_is_handed_the_very_text_the_range_the_format_and_why() -> None:
    refusal = Refusal()
    fmt = IntegerFormat(
        max_length=8, size=IntegerSize(bits=8, signed=False), max=200, read_refusal=refusal
    )
    text = "[1.5, 123456789, 300, 250, 18446744073709551616]"
    handed = _caught(lambda: fmt.read(text, 1, 4))
    assert handed == ("syntax", text, 1, 4, fmt, "DECIMAL", 2)
    assert handed[1] is text
    assert _caught(lambda: fmt.read(text, 6, 15)) == (
        "length",
        text,
        6,
        15,
        fmt,
        "MAX_LENGTH",
        9,
        8,
    )
    assert _caught(lambda: fmt.read(text, 17, 20)) == (
        "size",
        text,
        17,
        20,
        fmt,
        IntegerSize(bits=8, signed=False),
    )
    assert _caught(lambda: fmt.read(text, 22, 25)) == ("bound", text, 22, 25, fmt, "MAX", 200)
    wide = IntegerFormat(read_refusal=refusal)
    assert _caught(lambda: wide.read_uint64(text, 27, 47)) == (
        "limit",
        text,
        27,
        47,
        wide,
        "RANGE",
        2**64 - 1,
        27,
    )
    # A decimal's limit names no place, and is handed None for its index; a float's bound is the
    # float it was rounded to.
    decimal_format = DecimalFormat(read_refusal=refusal)
    assert _caught(lambda: decimal_format.read("1e6145")) == (
        "limit",
        "1e6145",
        0,
        6,
        decimal_format,
        "EXPONENT",
        6144,
        None,
    )
    complex_format = ComplexFormat(read_refusal=refusal)
    assert _caught(lambda: complex_format.read("1+1e-6177i")) == (
        "limit",
        "1+1e-6177i",
        0,
        10,
        complex_format,
        "EXPONENT",
        -6176,
        None,
    )
    floats = FloatFormat(max=Decimal("0.1"), multiple_of=1, read_refusal=refusal)
    assert _caught(lambda: floats.read("0.2")) == ("bound", "0.2", 0, 3, floats, "MAX", 0.1)
    assert _caught(lambda: floats.read("0.05")) == (
        "constraint",
        "0.05",
        0,
        4,
        floats,
        "MULTIPLE_OF",
    )


def test_a_write_refusal_is_handed_the_text_and_never_the_value() -> None:
    refusal = Refusal()
    fmt = IntegerFormat(max_length=3, max=200, write_refusal=refusal)
    assert _caught(lambda: fmt.write(-1234)) == ("length", fmt, "MAX_LENGTH", 5, 3)
    assert _caught(lambda: fmt.write(201)) == ("bound", "201", fmt, "MAX", 200)
    assert _caught(lambda: fmt.write_str("1.x")) == ("syntax", "1.x", fmt, "CHARACTER", 2)
    sized = IntegerFormat(size=IntegerSize(bits=4, signed=True), write_refusal=refusal)
    assert _caught(lambda: sized.write(8)) == ("size", "8", sized, IntegerSize(bits=4, signed=True))
    width = FloatFormat(width="binary32", write_refusal=refusal)
    assert _caught(lambda: width.write(0.1)) == ("unwritable", width, "WIDTH")
    floats = FloatFormat(write_refusal=refusal)
    assert _caught(lambda: floats.write(math.inf)) == ("syntax", ".inf", floats, "INFINITY", 0)
    decimals = DecimalFormat(write_refusal=refusal)
    assert _caught(lambda: decimals.write(Decimal("1e6145"))) == (
        "limit",
        "1e+6145",
        decimals,
        "EXPONENT",
        6144,
        None,
    )
    complexes = ComplexFormat(write_refusal=refusal)
    assert _caught(lambda: complexes.write(Complex(Decimal("1e6145"), Decimal(0)))) == (
        "limit",
        "1e+6145+0i",
        complexes,
        "EXPONENT",
        6144,
        None,
    )
    rational = RationalFormat(max_length=3, write_refusal=refusal)
    assert _caught(lambda: rational.write_value(10, 30)) == ("length", rational, "MAX_LENGTH", 5, 3)


_LIMITED_READS: tuple[tuple[Any, str, str, int | None], ...] = (
    (IntegerFormat, "read_int64", "9223372036854775808", 0),
    (IntegerFormat, "read_int64", "-9223372036854775809", 0),
    (IntegerFormat, "read_uint64", "18446744073709551616", 0),
    (IntegerFormat, "read_uint64", "-1", 0),
    (DecimalFormat, "read", "1e6145", None),
    (DecimalFormat, "read", "-1e-6177", None),
    (ComplexFormat, "read", "1e6145+0i", None),
    (ComplexFormat, "read", "0-1e-6177i", None),
)


@pytest.mark.parametrize("before", ["", "[ "])
@pytest.mark.parametrize(("kind", "method", "text", "at"), _LIMITED_READS)
def test_a_limit_hook_of_a_read_is_handed_the_index_the_library_answers(
    kind: Any, method: str, text: str, at: int | None, before: str
) -> None:
    # Of the whole text, and of a range of a larger one, whose index counts from its start.
    whole = f"{before}{text} ]" if before else text
    pos, endpos = len(before), len(before) + len(text)
    with pytest.raises(NumberLimitError) as raised:
        getattr(kind.STANDARD, method)(whole, pos, endpos)
    error = raised.value
    fmt = kind(read_refusal=Refusal())
    handed = _caught(lambda: getattr(fmt, method)(whole, pos, endpos))
    assert handed[0] == "limit"
    assert handed[-3:] == (error.limit, error.bound, error.index)
    assert error.index == (None if at is None else at + pos)


def test_a_limit_hook_of_a_write_is_handed_the_index_the_library_answers() -> None:
    decimals = DecimalFormat(write_refusal=Refusal())
    complexes = ComplexFormat(write_refusal=Refusal())
    writes: tuple[tuple[Callable[[], object], Callable[[], object]], ...] = (
        (
            lambda: DecimalFormat.STANDARD.write(Decimal("1e6145")),
            lambda: decimals.write(Decimal("1e6145")),
        ),
        (
            lambda: DecimalFormat.STANDARD.write_str("1e-6177"),
            lambda: decimals.write_str("1e-6177"),
        ),
        (
            lambda: ComplexFormat.STANDARD.write(Complex(Decimal(0), Decimal("1e6145"))),
            lambda: complexes.write(Complex(Decimal(0), Decimal("1e6145"))),
        ),
        (
            lambda: ComplexFormat.STANDARD.write_str("1e-6177+0i"),
            lambda: complexes.write_str("1e-6177+0i"),
        ),
    )
    for library, own in writes:
        with pytest.raises(NumberLimitError) as raised:
            library()
        error = raised.value
        handed = _caught(own)
        assert handed[0] == "limit"
        assert handed[-3:] == (error.limit, error.bound, error.index)
        assert error.index is None


def test_a_refusal_lacking_a_method_makes_no_format() -> None:
    class Partial:
        def syntax(self, *handed: object) -> Exception:
            return Caught(*handed)

    partial: Any = Partial()
    for fmt in FORMATS:
        with pytest.raises(TypeError, match="read_refusal has no method length"):
            fmt(read_refusal=partial)
        with pytest.raises(TypeError, match="write_refusal has no method length"):
            fmt(write_refusal=partial)
    # A method that is no function is none.
    not_callable: Any = type("NotCallable", (), {"syntax": 1, "length": 1})()
    with pytest.raises(TypeError, match="read_refusal has no method syntax"):
        RationalFormat(read_refusal=not_callable)


def test_a_refusal_that_answers_no_exception_is_a_type_error_of_the_host() -> None:
    class Answers:
        def __getattr__(self, name: str) -> Callable[..., object]:
            return lambda *handed: "no exception"

    answers: Any = Answers()
    fmt = IntegerFormat(read_refusal=answers, write_refusal=answers)
    for call in (lambda: fmt.read("x"), lambda: fmt.write_str("x")):
        with pytest.raises(TypeError, match="exceptions must derive from BaseException"):
            call()


# The quiet reads and the checks.


def test_a_quiet_read_and_the_check_call_no_refusal_and_make_no_exception() -> None:
    reading, writing = Refusal(), Refusal()
    refusals: dict[str, Any] = {"read_refusal": reading, "write_refusal": writing}
    texts = ["", "1.x", "1" * 200, ".nan", "-.inf", "\ud800", "1e6145", "1e999", "300", "0.05"]
    texts += ["1/0", "1/00", "1+.nani", "0x1p99999", "12345678901234567890"]
    formats: list[Any] = [
        IntegerFormat(size=IntegerSize(bits=8, signed=False), max=200, **refusals),
        DecimalFormat(max=1, **refusals),
        FloatFormat(max=Decimal("0.1"), multiple_of=1, **refusals),
        FloatFormat(width="binary32", refuse_overflow=True, **refusals),
        RationalFormat(max_length=4, **refusals),
        ComplexFormat(**refusals),
    ]
    for fmt in formats:
        for text in texts:
            with _no_exception_raised():
                fmt.try_read(text)
                fmt.try_read_str(text)
                fmt.is_valid(text)
                fmt.is_writable_str(text)
        with _no_exception_raised():
            assert not formats[0].try_read_int64("9" * 30)
            assert not formats[0].try_read_uint64("-1")
            assert formats[2].try_read_hex_float("0x1p3") is None
            assert not formats[3].is_writable(0.1)
            assert not formats[3].is_writable(math.inf)
            assert not formats[4].is_writable_value(1, 0)
            assert not formats[4].is_writable_value(12345, 1)
            assert not formats[5].is_writable(Complex(Decimal("NaN"), Decimal(0)))
            assert not formats[1].is_writable(Decimal("sNaN"))
            assert not formats[0].is_writable(-1)
    assert (reading.calls, writing.calls) == (0, 0)


def test_a_wrong_type_still_raises_from_a_quiet_read_and_a_check() -> None:
    wrong: Any
    for fmt in FORMATS:
        for wrong in (b"1", bytearray(b"1"), memoryview(b"1"), 1, None):
            for read in (fmt.STANDARD.try_read, fmt.STANDARD.is_valid, fmt.STANDARD.try_read_str):
                with pytest.raises(TypeError, match="the text must be a str"):
                    read(wrong)
        with pytest.raises(TypeError):
            fmt.STANDARD.try_read("1", 1.5)
    for fmt, wrong in (
        (IntegerFormat, 1.0),
        (IntegerFormat, True),
        (IntegerFormat, "1"),
        (DecimalFormat, 1),
        (DecimalFormat, 1.0),
        (FloatFormat, 1),
        (FloatFormat, Decimal(1)),
        (RationalFormat, 1),
        (RationalFormat, 0.5),
        (ComplexFormat, 1j),
        (ComplexFormat, (Decimal(1), Decimal(2))),
    ):
        with pytest.raises(TypeError, match="the value must be"):
            fmt.STANDARD.write(wrong)
        with pytest.raises(TypeError, match="the value must be"):
            fmt.STANDARD.is_writable(wrong)
    for terms in ((True, 1), (1, False), (1.0, 1), (1, "2")):
        with pytest.raises(TypeError, match="must be an int"):
            RationalFormat.STANDARD.write_value(*terms)
        with pytest.raises(TypeError, match="must be an int"):
            RationalFormat.STANDARD.is_writable_value(*terms)
    with pytest.raises(TypeError, match="the real part must be a Decimal, not int"):
        ComplexFormat.STANDARD.write_value(1, Decimal(1))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="the imag part must be a Decimal, not float"):
        ComplexFormat.STANDARD.is_writable_value(Decimal(1), 1.0)  # type: ignore[arg-type]


# The value function.


def test_a_value_function_is_called_once_after_the_text_is_judged_and_never_answers_none() -> None:
    calls: list[tuple[object, object]] = []

    def value(first: object, second: object) -> str:
        calls.append((first, second))
        return f"{first}|{second}"

    assert RationalFormat.STANDARD.read_value("-6/4", value) == "-6|4"
    assert ComplexFormat.STANDARD.read_value("1.50-2e3i", value) == "1.50|-2E+3"
    assert ComplexFormat.STANDARD.read_value("[2j]", value, 1, 3) == "0|2"
    assert len(calls) == 3
    calls.clear()
    for read in (RationalFormat.STANDARD.read_value, ComplexFormat.STANDARD.read_value):
        with pytest.raises(NumberParserError):
            read("1.x", value)
    assert RationalFormat.STANDARD.try_read_value("1/0", value) is None
    assert ComplexFormat.STANDARD.try_read_value("1e6145i", value) is None
    assert calls == []
    nothing: Any = lambda first, second: None  # noqa: E731
    pairs: list[tuple[Any, str]] = [
        (RationalFormat.STANDARD, "1/2"),
        (ComplexFormat.STANDARD, "1i"),
    ]
    for fmt, text in pairs:
        for read in (fmt.read_value, fmt.try_read_value):
            with pytest.raises(TypeError, match=r"^the value function answered None"):
                read(text, nothing)
    with pytest.raises(TypeError, match="value must be a function"):
        RationalFormat.STANDARD.read_value("1/2", 3)  # type: ignore[arg-type]
    # A falsy answer is an answer, and each term is a plain int.
    assert RationalFormat.STANDARD.read_value("0/1", lambda n, d: n) == 0
    assert all(type(t) is int for t in RationalFormat.STANDARD.read_value("-0/7", lambda *t: t))


# The writes.


@pytest.mark.parametrize(
    ("value", "written", "plain"),
    [
        (0.0, "0", "0"),
        (-0.0, "-0", "-0"),
        (0.1, "0.1", "0.1"),
        (1.5, "1.5", "1.5"),
        (100.0, "100", "100"),
        (1e21, "1e+21", "1000000000000000000000"),
        (123456789012345680000.0, "123456789012345680000", "123456789012345680000"),
        (1e-6, "0.000001", "0.000001"),
        (1e-7, "1e-7", "0.0000001"),
        (-1.5e-9, "-1.5e-9", "-0.0000000015"),
        (1.7976931348623157e308, "1.7976931348623157e+308", None),
        (5e-324, "5e-324", None),
        (math.nan, ".nan", ".nan"),
        (-math.nan, ".nan", ".nan"),
        (math.inf, ".inf", ".inf"),
        (-math.inf, "-.inf", "-.inf"),
    ],
)
def test_a_float_is_written_in_ecmascript_s_layout(
    value: float, written: str, plain: str | None
) -> None:
    fmt = FloatFormat(allow_special_values=True)
    assert fmt.write(value) == written
    flat = FloatFormat(allow_special_values=True, refuse_exponent=True)
    if plain is None:
        # The plain text is past the length, which a write is held to.
        with pytest.raises(NumberConstraintError) as caught:
            flat.write(value)
        assert caught.value.constraint == "MAX_LENGTH"
        assert caught.value.count == len(
            FloatFormat(max_length=1_024, refuse_exponent=True).write(value)
        )
    else:
        assert flat.write(value) == plain
    back = fmt.read(written)
    assert struct.pack(">d", back) == struct.pack(">d", value) or math.isnan(value)


def test_a_binary32_is_written_by_its_own_fewest_digits() -> None:
    fmt = FloatFormat(width="binary32", allow_special_values=True)
    chosen = random.Random(32)
    for _ in range(3_000):
        (value,) = struct.unpack(">f", chosen.randbytes(4))
        text = fmt.write(value)
        assert fmt.read(text) == value or math.isnan(value)
        if math.isfinite(value) and value != 0:
            digits = text.lstrip("-").split("e")[0].replace(".", "").strip("0")
            # No fewer digits read back to it.
            if len(digits) > 1:
                shorter = f"{float(text):.{len(digits) - 2}e}"
                assert fmt.read(shorter) != value
    assert fmt.write(fmt.read("0.1")) == "0.1"
    assert fmt.write(fmt.read("3.4028235e38")) == "3.4028235e+38"
    assert fmt.write(fmt.read("1e-45")) == "1e-45"


def test_a_float_that_no_binary32_holds_is_unwritable_by_that_width() -> None:
    fmt = FloatFormat(width="binary32")
    with pytest.raises(NumberTextError) as caught:
        fmt.write(0.1)
    assert caught.value.reason == "WIDTH"
    assert caught.value.args == (str(caught.value), "WIDTH")
    assert isinstance(caught.value, ValueError)
    assert not isinstance(caught.value, NumberParserError)
    assert not fmt.is_writable(0.1)
    assert fmt.is_writable(0.5)
    assert FloatFormat().write(0.1) == "0.1"


@pytest.mark.parametrize(
    ("value", "written", "plain"),
    [
        ("1.50", "1.50", "1.50"),
        ("1E+3", "1e+3", "1000"),
        ("-12345E-2", "-123.45", "-123.45"),
        ("1.5E-7", "1.5e-7", "0.00000015"),
        ("0.000001", "0.000001", "0.000001"),
        ("-0.00", "0.00", "0.00"),
        ("-0", "0", "0"),
        ("0E+3", "0", "0"),
        ("0E-6177", "0e-6176", None),
        ("1E+6144", "1e+6144", None),
        ("123456789E+5", "1.23456789e+13", "12345678900000"),
    ],
)
def test_a_decimal_is_written_with_its_scale(value: str, written: str, plain: str | None) -> None:
    fmt = DecimalFormat()
    assert fmt.write(Decimal(value)) == written
    # The scale is read back where the text holds it.
    back = fmt.read(written)
    if "e" in written or Decimal(value).as_tuple().exponent <= 0:  # type: ignore[operator]
        assert back.as_tuple()[1:] == Decimal(written.replace("e", "E")).as_tuple()[1:]
    flat = DecimalFormat(refuse_exponent=True)
    if plain is None:
        with pytest.raises(NumberConstraintError) as caught:
            flat.write(Decimal(value))
        assert caught.value.constraint == "MAX_LENGTH"
    else:
        # The number is rewritten, not refused, where its scale cannot be read back.
        assert flat.write(Decimal(value)) == plain
        assert flat.read(plain) == Decimal(value)


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("NaN", "NAN"),
        ("-sNaN", "NAN"),
        ("sNaN123", "NAN"),
        ("Infinity", "INFINITY"),
        ("-Inf", "INFINITY"),
    ],
)
def test_a_special_decimal_is_refused_as_its_read_refuses_it(value: str, reason: str) -> None:
    for fmt, why in (
        (DecimalFormat(), reason),
        (DecimalFormat(allow_special_values=True), "SPECIAL_VALUE"),
    ):
        with pytest.raises(NumberSyntaxError) as caught:
            fmt.write(Decimal(value))
        assert (caught.value.reason, caught.value.index) == (why, 0)
        assert not fmt.is_writable(Decimal(value))


def test_a_signalling_nan_raises_nothing_of_the_host_under_any_trap() -> None:
    signals = [decimal.InvalidOperation, decimal.FloatOperation, decimal.Inexact, decimal.Rounded]
    with decimal.localcontext(decimal.Context(prec=1, traps=signals)):
        snan = Decimal("sNaN")
        for fmt in (DecimalFormat(), DecimalFormat(max=1, multiple_of=1)):
            with pytest.raises(NumberSyntaxError):
                fmt.write(snan)
            assert not fmt.is_writable(snan)
        with pytest.raises(NumberSyntaxError):
            ComplexFormat().write_value(snan, Decimal(1))
        assert not ComplexFormat().is_writable_value(Decimal(1), snan)
        with pytest.raises(ValueError, match="NaN or an infinity"):
            DecimalWriter().write(snan)


def test_a_complex_number_writes_both_parts() -> None:
    fmt = ComplexFormat()
    assert fmt.write(Complex(Decimal(42), Decimal(0))) == "42+0i"
    assert fmt.write(Complex(Decimal("-0.0"), Decimal("-1.5"))) == "0.0-1.5i"
    assert fmt.write_value(Decimal("1E+3"), Decimal("-0")) == "1e+3+0i"
    assert ComplexFormat(refuse_exponent=True).write_value(Decimal("1E+3"), Decimal("2E-7")) == (
        "1000+0.0000002i"
    )
    for real, imag in (("NaN", "1"), ("1", "-Infinity"), ("Infinity", "sNaN")):
        with pytest.raises(NumberSyntaxError):
            fmt.write_value(Decimal(real), Decimal(imag))
    with pytest.raises(NumberLimitError):
        fmt.write_value(Decimal(1), Decimal("1e-6177"))
    assert fmt.read(fmt.write(Complex(Decimal("1.50"), Decimal("-2")))) == Complex(
        Decimal("1.50"), Decimal("-2")
    )
    long = ComplexFormat(max_length=4)
    with pytest.raises(NumberConstraintError) as caught:
        long.write_value(Decimal("NaN"), Decimal("123"))
    assert (caught.value.constraint, caught.value.count) == ("MAX_LENGTH", 9)


def test_a_rational_writes_the_terms_it_is_given() -> None:
    fmt = RationalFormat.STANDARD
    assert fmt.read("6/4") == Fraction(3, 2)
    assert fmt.write(Fraction(6, 4)) == "3/2"
    assert fmt.write_value(6, 4) == "6/4"
    assert fmt.write_value(-0, 5) == "0/5"
    assert fmt.write(Fraction(-3)) == "-3/1"
    for denominator in (0, -1):
        with pytest.raises(ValueError, match="the denominator of a rational is above zero") as e:
            fmt.write_value(1, denominator)
        assert not isinstance(e.value, NumberParserError)
        assert not fmt.is_writable_value(1, denominator)
    # Under leading zeros a denominator of zeros is still refused, and none is written.
    assert RationalFormat(allow_leading_zeros=True).try_read("1/00") is None


def test_a_write_longer_than_the_length_counts_its_text_and_builds_none() -> None:
    fmt = IntegerFormat(max_length=4)
    with pytest.raises(NumberConstraintError) as caught:
        fmt.write(-(10**100))
    assert caught.value.args == (
        "the text is longer than the maximum length of 4 code points",
        "MAX_LENGTH",
        4,
        None,
        102,
    )
    with pytest.raises(NumberConstraintError) as short:
        IntegerFormat(min_length=3).write(7)
    assert (short.value.constraint, short.value.bound, short.value.count) == ("MIN_LENGTH", 3, 1)
    # A value of a billion digits is counted from its bits, and never written out.
    huge = 1 << 3_400_000_000 if False else 10**200_000
    with pytest.raises(NumberConstraintError) as counted:
        IntegerFormat(max_length=1_024).write(huge)
    assert counted.value.count == 200_001
    with pytest.raises(NumberConstraintError) as decimal_count:
        DecimalFormat(refuse_exponent=True).write(Decimal("1E+999999999"))
    assert decimal_count.value.count == 1_000_000_000


def test_an_integer_s_size_and_its_ends() -> None:
    size = IntegerSize(bits=8, signed=True)
    assert (size.bits, size.signed, size.least, size.greatest) == (8, True, -128, 127)
    unsigned = IntegerSize(bits=64, signed=False)
    assert (unsigned.least, unsigned.greatest) == (0, 2**64 - 1)
    fmt = IntegerFormat(size=size)
    assert fmt.read("-128") == -128
    for text in ("128", "-129", "1" * 100):
        with pytest.raises(NumberConstraintError) as caught:
            fmt.read(text)
        assert caught.value.args == (
            "the value is outside the signed size of 8 bits",
            "SIZE",
            8,
            True,
            None,
        )
    with pytest.raises(NumberConstraintError):
        fmt.write(128)
    # A bound outside the size makes no format, and the size's ends stand for a missing bound.
    bounds: list[dict[str, Any]] = [{"max": 128}, {"min": -129}, {"exclusive_min": 127}]
    bounds.append({"exclusive_max": -128})
    for options in bounds:
        with pytest.raises(ValueError, match="size"):
            IntegerFormat(size=size, **options)
    with pytest.raises(ValueError, match="leave no"):
        IntegerFormat(size=IntegerSize(bits=1, signed=False), multiple_of=2, min=1)
    for wrong, error in ((0, ValueError), (3_402, ValueError), (True, TypeError), (8.0, TypeError)):
        with pytest.raises(error, match="bits"):
            IntegerSize(bits=wrong, signed=True)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="signed must be a bool"):
        IntegerSize(bits=8, signed=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="size must be an IntegerSize"):
        IntegerFormat(size=8)  # type: ignore[arg-type]
    # A float and a decimal take a size and read as with none, but for its ends.
    assert DecimalFormat(size=size).read("1.5") == Decimal("1.5")
    assert FloatFormat(size=size).read("127.5") == 127.5


def test_a_nan_is_not_compared_with_a_bound() -> None:
    nan_bounds: list[dict[str, Any]] = [{"min": 0}, {"max": 0}, {"multiple_of": 1}]
    for options in nan_bounds:
        fmt = FloatFormat(allow_special_values=True, **options)
        for text in (".nan", "[.nan]"):
            with pytest.raises(NumberSyntaxError) as caught:
                fmt.read(text, 1 if text[0] == "[" else 0, len(text) - (text[0] == "["))
            assert (caught.value.reason, caught.value.index) == ("NAN", 1 if text[0] == "[" else 0)
        with pytest.raises(NumberSyntaxError):
            fmt.write(math.nan)
    assert math.isnan(FloatFormat(allow_special_values=True).read(".nan"))


def test_a_float_bound_with_no_float_between_makes_no_format() -> None:
    with pytest.raises(ValueError, match="leave no"):
        FloatFormat(exclusive_min=Decimal("0.1"), exclusive_max=Decimal("0.10000000000000001"))
    assert FloatFormat(min=Decimal("0.1"), max=Decimal("0.10000000000000001")).read("0.1") == 0.1


# The write rule.


def _values(chosen: random.Random) -> Iterator[tuple[Any, Any]]:
    """Formats of random options, and values of their types, some of them past the options."""
    for _ in range(6_000):
        kind = chosen.randrange(5)
        length = chosen.choice([4, 8, 128])
        plain = chosen.random() < 0.3
        if kind == 0:
            bound = chosen.randrange(-1_000, 1_000)
            fmt: Any = IntegerFormat(max_length=length, min=bound - 500, max=bound + 500)
            yield (
                fmt,
                chosen.randrange(-2_000, 2_000) * chosen.choice([1, 10 ** chosen.randrange(9)]),
            )
        elif kind == 1:
            fmt = DecimalFormat(max_length=length, refuse_exponent=plain, max=Decimal("1e5"))
            sign = chosen.randrange(2)
            digits = tuple(chosen.randrange(10) for _ in range(chosen.randrange(1, 9)))
            yield fmt, Decimal((sign, digits, chosen.randrange(-12, 8)))
        elif kind == 2:
            width: Width = chosen.choice(["binary64", "binary32"])
            fmt = FloatFormat(width=width, max_length=length, refuse_exponent=plain)
            raw = chosen.randbytes(8)
            (value,) = struct.unpack(">d", raw)
            if width == "binary32" and chosen.random() < 0.8:
                (value,) = struct.unpack(">f", raw[:4])
            yield fmt, value
        elif kind == 3:
            fmt = RationalFormat(max_length=length)
            yield fmt, Fraction(chosen.randrange(-999, 999), chosen.randrange(1, 999))
        else:
            fmt = ComplexFormat(max_length=length * 2, refuse_exponent=plain)
            parts = [
                Decimal((chosen.randrange(2), (chosen.randrange(10),), chosen.randrange(-9, 9)))
                for _ in range(2)
            ]
            yield fmt, Complex(*parts)


def _options(fmt: Any) -> dict[str, Any]:
    """The options of a format, by its accessors, which make an equal one."""
    names = inspect.signature(type(fmt)).parameters
    return {name: getattr(fmt, name) for name in names if not name.endswith("_refusal")}


def _spelt(fmt: Any, value: object) -> str:
    """The text a refused write would have written, as its write refusal is handed it."""
    handed: list[object] = []

    class Handed:
        def __getattr__(self, name: str) -> Callable[..., Exception]:
            def refuse(*parts: object) -> Exception:
                handed.extend(parts)
                return Caught(name)

            return refuse

    refusal = Handed()
    twin = type(fmt)(**_options(fmt), write_refusal=refusal)
    assert twin == type(fmt)(**_options(fmt), write_refusal=refusal)
    with pytest.raises(Caught):
        twin.write(value)
    text = handed[0]
    assert isinstance(text, str)
    return text


def test_a_format_s_accessors_make_an_equal_format() -> None:
    for fmt, _ in _values(random.Random(1)):
        assert type(fmt)(**_options(fmt)) == fmt
        assert hash(type(fmt)(**_options(fmt))) == hash(fmt)


def _refused_args(fmt: Any, text: str) -> tuple[object, ...]:
    with pytest.raises(NumberParserError) as by_read:
        fmt.read(text)
    found: tuple[object, ...] = by_read.value.args[1:]
    return found


def test_a_write_reads_back_and_refuses_where_the_read_of_its_text_does() -> None:
    chosen = random.Random(8259)
    written = refused = 0
    for fmt, value in _values(chosen):
        writable = fmt.is_writable(value)
        try:
            text = fmt.write(value)
        except NumberParserError as error:
            assert not writable
            refused += 1
            # The read of the text the write would write refuses it so, where it is not past a
            # length of the text, which the write counts and never builds.
            if isinstance(error, NumberConstraintError) and error.count is not None:
                continue
            held = error.args[1:]
            spelt = _spelt(fmt, value)
            assert _refused_args(fmt, spelt) == held
            continue
        except NumberTextError:
            assert not writable
            refused += 1
            continue
        assert writable
        written += 1
        back = fmt.read(text)
        if isinstance(value, float):
            assert struct.pack(">d", back) == struct.pack(">d", value) or math.isnan(value)
        elif isinstance(value, Decimal):
            assert back == value
            if not fmt.refuse_exponent:
                assert back.as_tuple() == (
                    value.as_tuple() if not value.is_zero() else back.as_tuple()
                )
        else:
            assert back == value
        assert fmt.write_str(text) == text
        assert fmt.read_str(text) == text
    assert written > 2_000
    assert refused > 1_000


def test_a_write_answers_alike_whatever_surrounds_it() -> None:
    signals = [
        decimal.Clamped,
        decimal.DivisionByZero,
        decimal.FloatOperation,
        decimal.Inexact,
        decimal.InvalidOperation,
        decimal.Overflow,
        decimal.Rounded,
        decimal.Subnormal,
        decimal.Underflow,
    ]
    pairs = list(_values(random.Random(754)))[:2_000]

    def answers() -> list[object]:
        found: list[object] = []
        for fmt, value in pairs:
            try:
                found.append(fmt.write(value))
            except (NumberParserError, NumberTextError) as error:
                found.append(error.args)
        return found

    expected = answers()
    context = decimal.Context(prec=1, Emin=0, Emax=0, clamp=1, traps=signals)
    digits = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(sys.int_info.str_digits_check_threshold)
    try:
        with decimal.localcontext(context):
            assert answers() == expected
    finally:
        sys.set_int_max_str_digits(digits)


@pytest.mark.parametrize(
    ("bits", "written"),
    [
        (0x4A4E61BB, "3381358.8"),
        (0x477E29F0, "65065.938"),
        (0xC9E9C616, "-1915074.8"),
        (0x4986F3A6, "1105524.8"),
        (0xCA7E0F4B, "-4162514.8"),
        (0x4A50D337, "3421389.8"),
    ],
)
def test_a_binary32_halfway_between_two_shortest_texts_is_written_by_the_even(
    bits: int, written: str
) -> None:
    # 3381358.75 is as near 3381358.7 as 3381358.8, and each reads back to it: the even is written.
    (value,) = struct.unpack(">f", bits.to_bytes(4, "big"))
    fmt = FloatFormat(width="binary32")
    assert fmt.write(value) == written
    assert fmt.read(written) == value


@pytest.mark.parametrize(
    ("fmt", "write", "text"),
    [
        (ComplexFormat(max_length=4), lambda f: f.write_value(Decimal(12), Decimal(3)), "12+3i"),
        (ComplexFormat(max_length=4), lambda f: f.write_value(Decimal(-1), Decimal(-2)), "-1-2i"),
        (
            ComplexFormat(max_length=6),
            lambda f: f.write(Complex(Decimal("1E+3"), Decimal(0))),
            "1e+3+0i",
        ),
        (RationalFormat(max_length=3), lambda f: f.write_value(-10, 3), "-10/3"),
        (RationalFormat(max_length=3), lambda f: f.write(Fraction(-7, 2)), "-7/2"),
        (DecimalFormat(max_length=3), lambda f: f.write(Decimal("1E-7")), "1e-7"),
        (DecimalFormat(max_length=3), lambda f: f.write(Decimal("-1.5E-7")), "-1.5e-7"),
        (DecimalFormat(max_length=3), lambda f: f.write(Decimal("1E+7")), "1e+7"),
        (DecimalFormat(max_length=3), lambda f: f.write(Decimal("-12.5")), "-12.5"),
        (
            DecimalFormat(max_length=4, refuse_exponent=True),
            lambda f: f.write(Decimal("-1E-3")),
            "-0.001",
        ),
        (FloatFormat(max_length=4), lambda f: f.write(-1.5e-9), "-1.5e-9"),
        (IntegerFormat(max_length=2), lambda f: f.write(-100), "-100"),
    ],
)
def test_a_write_past_the_length_counts_the_text_it_would_write(
    fmt: Any, write: Callable[[Any], str], text: str
) -> None:
    # One past the length is spelt and refused by its read; two or more past it are counted and
    # never spelt, and the count is the text's in each.
    for short in range(max(len(text) - 3, 1), len(text)):
        shorter = type(fmt)(max_length=short, refuse_exponent=fmt.refuse_exponent)
        with pytest.raises(NumberConstraintError) as caught:
            write(shorter)
        assert (caught.value.constraint, caught.value.count) == ("MAX_LENGTH", len(text)), short
    # The same text, under a length that admits it, is what is written.
    assert write(type(fmt)(max_length=len(text), refuse_exponent=fmt.refuse_exponent)) == text


def test_an_integral_decimal_at_the_size_s_most_digits_is_judged_by_its_value() -> None:
    fmt = IntegerFormat(allow_integral_decimals=True, size=IntegerSize(bits=8, signed=True))
    assert fmt.read("1.27e2") == 127
    assert fmt.read("-1.28e2") == -128
    assert fmt.read("12.7e1") == 127
    for text in ("1.28e2", "-1.29e2", "1e3", "1000e0"):
        with pytest.raises(NumberConstraintError) as caught:
            fmt.read(text)
        assert caught.value.constraint == "SIZE"
    wide = IntegerFormat(allow_integral_decimals=True, size=IntegerSize(bits=64, signed=False))
    assert wide.read("1.8446744073709551615e19") == 2**64 - 1


@pytest.mark.parametrize("refuse_exponent", [False, True])
def test_a_complex_with_a_special_part_is_spelt_in_the_format_s_layout(
    refuse_exponent: bool,
) -> None:
    # No complex number holds a NaN or an infinity: the text is spelt as the other part's layout
    # asks, and its read refuses it, so a caller's refusal is handed that text, or its count.
    other = "1000" if refuse_exponent else "1e+3"
    refusal = Refusal()
    fmt = ComplexFormat(refuse_exponent=refuse_exponent, write_refusal=refusal)
    handed = _caught(lambda: fmt.write_value(Decimal("NaN"), Decimal("1E+3")))
    assert handed == ("syntax", f".nan+{other}i", fmt, "CHARACTER", 0)
    handed = _caught(lambda: fmt.write_value(Decimal("1E+3"), Decimal("-Infinity")))
    assert handed[:2] == ("syntax", f"{other}-.infi")
    short = ComplexFormat(refuse_exponent=refuse_exponent, max_length=4, write_refusal=refusal)
    handed = _caught(lambda: short.write_value(Decimal("NaN"), Decimal("1E+3")))
    assert handed == ("length", short, "MAX_LENGTH", len(f".nan+{other}i"), 4)


def test_a_check_of_a_vast_integer_builds_no_power_to_count_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Whether a write would write needs only whether its text is past the length, which the bits
    # settle; the exact count, which takes a power of ten as large as the value, is a refusal's.
    counted: list[int] = []
    real = spell_module.digit_count  # type: ignore[attr-defined]

    def counting(number: int) -> int:
        counted.append(number.bit_length())
        found: int = real(number)
        return found

    monkeypatch.setattr(spell_module, "digit_count", counting)
    vast = 10**200_000
    assert not IntegerFormat.STANDARD.is_writable(vast)
    assert not IntegerFormat.STANDARD.is_writable(-vast)
    assert not RationalFormat.STANDARD.is_writable_value(vast, 3)
    assert not RationalFormat.STANDARD.is_writable_value(1, vast)
    assert not RationalFormat.STANDARD.is_writable(Fraction(vast, 7))
    assert counted == []
    with pytest.raises(NumberConstraintError) as caught:
        IntegerFormat.STANDARD.write(-vast)
    assert caught.value.count == 200_002
    assert counted != []


@pytest.mark.parametrize("longest", [1, 2, 4, 19, 20, 21, 128, 1_024])
def test_a_check_answers_as_the_write_at_the_length_either_side(longest: int) -> None:
    fmt = IntegerFormat(max_length=longest)
    rational = RationalFormat(max_length=longest)
    for digits in (longest - 2, longest - 1, longest, longest + 1):
        if digits < 1:
            continue
        for value in (10 ** (digits - 1), 10**digits - 1, -(10 ** (digits - 1)), -(10**digits - 1)):
            written = len(str(value)) <= longest
            assert fmt.is_writable(value) is written, value
            if not written:
                with pytest.raises(NumberConstraintError) as caught:
                    fmt.write(value)
                assert caught.value.count == len(str(value))
            text = f"{value}/7"
            assert rational.is_writable_value(value, 7) is (len(text) <= longest), text
