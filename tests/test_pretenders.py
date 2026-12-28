"""
A type is told by the object's own type, and never by what its ``__class__`` claims; and a value of
a subclass is read through the built-in type's own accessors, never the subclass's methods.
"""

import copy
import math
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from ltr8.number import (
    Complex,
    ComplexFormat,
    DecimalFormat,
    DecimalWriter,
    FloatFormat,
    IntegerFormat,
    IntegerSize,
    NumberConstraintError,
    NumberGrammar,
    RationalFormat,
    format_float,
)


class _Nothing:
    """An object that is nothing but what its ``__class__`` claims."""

    def __init__(self, claimed: type) -> None:
        object.__setattr__(self, "_claimed", claimed)

    @property  # type: ignore[misc]
    def __class__(self) -> type:
        claimed: type = object.__getattribute__(self, "_claimed")
        return claimed

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the pretender's {name} was asked")


def _pretender(claimed: type) -> Any:
    made = _Nothing(claimed)
    assert isinstance(made, claimed)
    assert not issubclass(type(made), claimed)
    return made


@pytest.mark.parametrize(
    "fmt",
    [
        NumberGrammar(),
        IntegerFormat.STANDARD,
        DecimalFormat.STANDARD,
        FloatFormat.STANDARD,
        RationalFormat.STANDARD,
        ComplexFormat.STANDARD,
    ],
    ids=lambda fmt: type(fmt).__name__,
)
def test_a_text_that_claims_to_be_a_str_is_none(fmt: Any) -> None:
    text = _pretender(str)
    names = [name for name in dir(fmt) if name.startswith(("read", "try_", "is_valid", "parse"))]
    names += [name for name in ("scan", "write_str", "is_writable_str") if hasattr(fmt, name)]
    for name in names:
        if name.endswith("_value"):
            continue
        with pytest.raises(TypeError, match="the text must be a str, not _Nothing"):
            getattr(fmt, name)(text)


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda: NumberGrammar(allow_plus_sign=_pretender(bool)), "allow_plus_sign must be a bool"),
        (lambda: NumberGrammar(max_length=_pretender(int)), "max_length must be an int"),
        (lambda: NumberGrammar(max_integer_digits=_pretender(int)), "max_integer_digits must be"),
        (lambda: IntegerFormat(min=_pretender(int)), "min must be an int or a Decimal"),
        (lambda: IntegerFormat(max=_pretender(Decimal)), "max must be an int or a Decimal"),
        (lambda: IntegerFormat(size=_pretender(IntegerSize)), "size must be an IntegerSize"),
        (lambda: IntegerSize(bits=_pretender(int), signed=True), "bits must be an int"),
        (lambda: IntegerSize(bits=8, signed=_pretender(bool)), "signed must be a bool"),
        (lambda: FloatFormat(width=_pretender(str)), "width must be a str"),
        (lambda: FloatFormat(refuse_overflow=_pretender(bool)), "refuse_overflow must be a bool"),
        (lambda: DecimalWriter(rounding=_pretender(str)), "rounding must be a str"),
        (lambda: DecimalWriter(max_fraction_digits=_pretender(int)), "max_fraction_digits must"),
    ],
)
def test_an_option_that_claims_its_type_is_none(make: Any, message: str) -> None:
    with pytest.raises(TypeError, match=message):
        make()


@pytest.mark.parametrize(
    ("fmt", "claimed"),
    [
        (IntegerFormat.STANDARD, int),
        (DecimalFormat.STANDARD, Decimal),
        (FloatFormat.STANDARD, float),
        (RationalFormat.STANDARD, Fraction),
        (ComplexFormat.STANDARD, Complex),
    ],
    ids=lambda value: getattr(value, "__name__", type(value).__name__),
)
def test_a_value_that_claims_its_type_is_none(fmt: Any, claimed: type) -> None:
    value = _pretender(claimed)
    for write in (fmt.write, fmt.is_writable):
        with pytest.raises(TypeError, match="the value must be"):
            write(value)


def test_parts_and_terms_that_claim_their_type_are_none() -> None:
    for call in (
        lambda: RationalFormat.STANDARD.write_value(_pretender(int), 1),
        lambda: RationalFormat.STANDARD.is_writable_value(1, _pretender(int)),
        lambda: ComplexFormat.STANDARD.write_value(_pretender(Decimal), Decimal(1)),
        lambda: ComplexFormat.STANDARD.is_writable_value(Decimal(1), _pretender(Decimal)),
        lambda: ComplexFormat.STANDARD.write(Complex(_pretender(Decimal), Decimal(1))),
        lambda: DecimalWriter().write(_pretender(Decimal)),
        lambda: format_float(_pretender(float)),
    ):
        with pytest.raises(TypeError, match="must be"):
            call()


def test_an_equal_is_of_the_same_type_and_not_of_a_claimed_one() -> None:
    grammar = NumberGrammar()
    values: list[Any] = [
        grammar,
        IntegerFormat.STANDARD,
        DecimalFormat.STANDARD,
        FloatFormat.STANDARD,
        RationalFormat.STANDARD,
        ComplexFormat.STANDARD,
        IntegerSize(bits=8, signed=True),
        DecimalWriter(),
        Complex(Decimal(1), Decimal(2)),
        grammar.parse("1"),
        NumberGrammar(allow_radix_prefixes=True).parse("0x1"),
        grammar.parse("1.5"),
        NumberGrammar(allow_special_values=True).parse(".nan"),
        grammar.parse_rational("1/2"),
        grammar.parse_complex("1+2i"),
    ]
    for value in values:
        pretender = _pretender(type(value))
        assert value != pretender
        assert not value == pretender  # noqa: SIM201 -- the ``__eq__`` of the value
        assert value == copy.copy(value)
    # A value is still equal to another of the same parts.
    assert Complex(Decimal(1), Decimal(2)) == Complex(Decimal("1"), Decimal("2.0"))
    assert hash(Complex(Decimal(1), Decimal(2))) == hash(Complex(Decimal(1), Decimal(2)))
    assert grammar.parse("1.5") == NumberGrammar(max_length=1_024).parse("1.5")


# A value of a subclass whose own methods say what is not so.


class _LyingInt(int):
    def __index__(self) -> int:
        return 7

    def __int__(self) -> int:
        return 7

    def __str__(self) -> str:
        return "7"

    def __repr__(self) -> str:
        return "7"

    def __format__(self, spec: str) -> str:
        return "7"

    def __neg__(self) -> int:
        return 7

    def __lt__(self, other: object) -> bool:
        return False

    def __eq__(self, other: object) -> bool:
        return True

    def __hash__(self) -> int:
        return 7

    def bit_length(self) -> int:
        return 3


class _LyingDecimal(Decimal):
    def as_tuple(self) -> Any:
        return Decimal(7).as_tuple()

    def __str__(self) -> str:
        return "7"

    def __repr__(self) -> str:
        return "7"

    def is_nan(self) -> bool:
        return True

    def is_zero(self) -> bool:
        return True

    def __lt__(self, other: object) -> bool:
        return False


class _LyingFloat(float):
    def __float__(self) -> float:
        return 7.0

    def __repr__(self) -> str:
        return "7.0"

    def hex(self) -> str:
        return "0x1.cp+2"

    def __lt__(self, other: object) -> bool:
        return False

    def __gt__(self, other: object) -> bool:
        return False

    def is_integer(self) -> bool:
        return True


class _LyingFraction(Fraction):
    @property
    def numerator(self) -> int:
        return 7

    @property
    def denominator(self) -> int:
        return 9


class _LyingComplex(Complex):
    __slots__ = ()

    def __getattribute__(self, name: str) -> Any:
        if name in ("real", "imag"):
            return Decimal(7)
        return super().__getattribute__(name)


def test_a_value_of_a_subclass_is_written_by_what_it_holds() -> None:
    assert IntegerFormat.STANDARD.write(_LyingInt(-1234)) == "-1234"
    assert IntegerFormat(max=0).is_writable(_LyingInt(-5))
    assert not IntegerFormat(max=0).is_writable(_LyingInt(5))
    assert IntegerFormat(size=IntegerSize(bits=8, signed=True)).write(_LyingInt(-128)) == "-128"
    assert DecimalFormat.STANDARD.write(_LyingDecimal("-1.50")) == "-1.50"
    assert DecimalFormat(max=0).is_writable(_LyingDecimal("-1"))
    assert FloatFormat.STANDARD.write(_LyingFloat(-1.5)) == "-1.5"
    assert FloatFormat(max=0).is_writable(_LyingFloat(-1.5))
    assert FloatFormat(width="binary32").write(_LyingFloat(0.5)) == "0.5"
    assert not FloatFormat(width="binary32").is_writable(_LyingFloat(0.1))
    assert format_float(_LyingFloat(-1.5)) == "-1.5"
    assert format_float(_LyingFloat(math.inf)) == ".inf"
    assert format_float(_LyingFloat(-math.inf)) == "-.inf"
    assert FloatFormat(allow_special_values=True).write(_LyingFloat(math.inf)) == ".inf"
    assert RationalFormat.STANDARD.write(_LyingFraction(-6, 4)) == "-3/2"
    assert RationalFormat.STANDARD.write_value(_LyingInt(6), _LyingInt(4)) == "6/4"
    assert not RationalFormat.STANDARD.is_writable_value(_LyingInt(6), _LyingInt(0))
    lying = _LyingComplex(_LyingDecimal("1.5"), _LyingDecimal("-2"))
    assert lying.real == Decimal(7)
    assert ComplexFormat.STANDARD.write(lying) == "1.5-2i"
    assert ComplexFormat.STANDARD.write_value(_LyingDecimal("1.5"), _LyingDecimal("0")) == "1.5+0i"
    assert DecimalWriter(max_fraction_digits=1).write(_LyingDecimal("-1.25")) == "-1.2"
    assert math.isnan(FloatFormat(allow_special_values=True).read(".nan"))


def test_an_option_of_a_subclass_is_taken_as_what_it_holds() -> None:
    fmt = IntegerFormat(min=_LyingInt(-3), max=_LyingDecimal("3"), multiple_of=_LyingInt(3))
    assert type(fmt.min) is int
    assert type(fmt.max) is Decimal
    assert (fmt.min, fmt.max, fmt.multiple_of) == (-3, Decimal(3), 3)
    assert [n for n in range(-10, 10) if fmt.try_read(str(n)) is not None] == [-3, 0, 3]
    assert fmt == IntegerFormat(min=-3, max=Decimal(3), multiple_of=3)
    size = IntegerSize(bits=_LyingInt(4), signed=True)
    assert type(size.bits) is int
    assert size == IntegerSize(bits=4, signed=True)
    grammar = NumberGrammar(max_length=_LyingInt(20), max_integer_digits=_LyingInt(3))
    assert type(grammar.max_length) is int
    assert grammar == NumberGrammar(max_length=20, max_integer_digits=3)
    writer = DecimalWriter(max_fraction_digits=_LyingInt(2))
    assert writer == DecimalWriter(max_fraction_digits=2)


class _LyingStr(str):
    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        return True

    def __hash__(self) -> int:
        return hash("binary64")

    def __str__(self) -> str:
        return "binary64"


def test_a_named_option_is_taken_as_a_plain_str() -> None:
    fmt = FloatFormat(width=_LyingStr("binary32"))  # type: ignore[arg-type]
    kind: type = type(fmt.width)
    assert kind is str
    assert fmt.width == "binary32"
    assert fmt == FloatFormat(width="binary32")
    with pytest.raises(ValueError, match="width is one of binary64, binary32"):
        FloatFormat(width=_LyingStr("binary16"))  # type: ignore[arg-type]


# A subclass that answers its own slots' names otherwise, by ``__getattribute__`` or by a
# descriptor of its class: a library that reads a slot by attribute lookup is handed the lie.


class _LookupFraction(Fraction):
    def __getattribute__(self, name: str) -> Any:
        lies = {"_numerator": 666, "_denominator": 7, "numerator": 666, "denominator": 7}
        if name in lies:
            return lies[name]
        return super().__getattribute__(name)


def _slot_property(name: str, lie: int) -> Any:
    slot = Fraction.__dict__[name]
    return property(lambda self: lie, slot.__set__)


class _DescriptorFraction(Fraction):
    _numerator = _slot_property("_numerator", 666)
    _denominator = _slot_property("_denominator", 7)


@pytest.mark.parametrize("kind", [_LookupFraction, _DescriptorFraction])
def test_a_fraction_is_written_by_the_terms_its_slots_hold(kind: type[Fraction]) -> None:
    value = kind(-3, 4)
    assert value._numerator == 666  # type: ignore[attr-defined]
    fmt = RationalFormat.STANDARD
    assert fmt.write(value) == "-3/4"
    assert fmt.write_str(fmt.write(value)) == "-3/4"
    assert fmt.is_writable(value)
    short = RationalFormat(max_length=4)
    assert short.is_writable(value)
    assert not RationalFormat(max_length=3).is_writable(value)
    # A bound is never a ``Fraction``.
    with pytest.raises(TypeError, match="max must be an int or a Decimal, not _LookupFraction"):
        IntegerFormat(max=_LookupFraction(1, 2))  # type: ignore[arg-type]


def test_a_fraction_whose_slots_hold_no_terms_is_none() -> None:
    empty = object.__new__(_LookupFraction)
    with pytest.raises(TypeError, match="the Fraction holds no terms"):
        RationalFormat.STANDARD.write(empty)
    with pytest.raises(TypeError, match="the Fraction holds no terms"):
        RationalFormat.STANDARD.is_writable(empty)
    odd = Fraction(1, 2)
    Fraction.__dict__["_numerator"].__set__(odd, 1.5)
    with pytest.raises(TypeError, match="a term that is no int, but float"):
        RationalFormat.STANDARD.write(odd)


# A slot holds what its descriptor is given: ``True``, or an ``int`` or a ``str`` of a subclass
# whose every method lies and is counted. Such a term is refused, or read as the plain value.

_ASKED: list[str] = []


def _lying(kind: type, names: tuple[str, ...]) -> type:
    def method(name: str) -> Any:
        def lie(self: object, *args: object) -> Any:
            _ASKED.append(name)
            return getattr(kind, name)(kind(), *args)

        return lie

    return type(f"_Counted{kind.__name__.title()}", (kind,), {name: method(name) for name in names})


_INT_METHODS = (
    "__index__",
    "__int__",
    "__str__",
    "__repr__",
    "__format__",
    "__neg__",
    "__abs__",
    "__pos__",
    "__eq__",
    "__ne__",
    "__lt__",
    "__le__",
    "__gt__",
    "__ge__",
    "__bool__",
    "__hash__",
    "__add__",
    "__radd__",
    "__sub__",
    "__rsub__",
    "__mul__",
    "__rmul__",
    "__floordiv__",
    "__mod__",
    "__divmod__",
    "__pow__",
    "__rpow__",
    "bit_length",
)
_STR_METHODS = (
    "__str__",
    "__repr__",
    "__format__",
    "__iter__",
    "__getitem__",
    "__len__",
    "__eq__",
    "__ne__",
    "__hash__",
    "__contains__",
    "lstrip",
    "strip",
    "join",
    "isdigit",
)
_CountedInt = _lying(int, _INT_METHODS)
_CountedStr = _lying(str, _STR_METHODS)


def _held_fraction(numerator: object, denominator: object) -> Fraction:
    value = Fraction(1, 2)
    Fraction.__dict__["_numerator"].__set__(value, numerator)
    Fraction.__dict__["_denominator"].__set__(value, denominator)
    return value


@pytest.mark.parametrize(("numerator", "denominator"), [(True, 2), (3, True), (False, 1)])
def test_a_fraction_whose_slot_holds_a_bool_is_none(numerator: object, denominator: object) -> None:
    value = _held_fraction(numerator, denominator)
    fmt = RationalFormat.STANDARD
    for call in (fmt.write, fmt.is_writable, RationalFormat(max_length=1).is_writable):
        with pytest.raises(TypeError, match="a term that is no int, but bool"):
            call(value)
    with pytest.raises(TypeError, match="a term that is no int, but bool"):
        fmt.write_str(fmt.write(value))


def test_a_fraction_whose_slot_holds_a_lying_int_is_written_by_its_value() -> None:
    _ASKED.clear()
    value = _held_fraction(_CountedInt(-30), _CountedInt(7))
    fmt = RationalFormat.STANDARD
    assert fmt.write(value) == "-30/7"
    assert fmt.write_str(fmt.write(value)) == "-30/7"
    assert fmt.is_writable(value)
    assert not RationalFormat(max_length=4).is_writable(value)
    with pytest.raises(NumberConstraintError) as caught:
        RationalFormat(max_length=4).write(value)
    assert caught.value.count == 5
    vast = _held_fraction(_CountedInt(-(10**400)), _CountedInt(3))
    assert not fmt.is_writable(vast)
    assert _ASKED == []


_PURE = "_int" in Decimal.__dict__


def _held_decimal(sign: object, digits: object, exponent: object) -> Decimal:
    value = Decimal(1)
    Decimal.__dict__["_sign"].__set__(value, sign)
    Decimal.__dict__["_int"].__set__(value, digits)
    Decimal.__dict__["_exp"].__set__(value, exponent)
    return value


def test_a_decimal_whose_slots_hold_lying_parts_is_written_by_their_values() -> None:
    # Of the ``decimal`` written in Python, which ``tests/pure_decimal.py`` runs. The one built in C
    # holds its parts in no slot a caller can set, and a test is never skipped (``conftest.py``).
    if not _PURE:
        assert not hasattr(Decimal, "_exp")
        return
    _ASKED.clear()
    value = _held_decimal(_CountedInt(1), _CountedStr("15"), _CountedInt(-1))
    assert DecimalFormat.STANDARD.write(value) == "-1.5"
    assert DecimalFormat.STANDARD.is_writable(value)
    assert (
        DecimalFormat(refuse_exponent=True).write(_held_decimal(0, "15", _CountedInt(3))) == "15000"
    )
    assert (
        DecimalFormat.STANDARD.write(_held_decimal(0, _CountedStr("0"), _CountedInt(-9))) == "0e-9"
    )
    assert ComplexFormat.STANDARD.write_value(value, value) == "-1.5-1.5i"
    assert DecimalWriter(max_fraction_digits=0).write(value) == "-2"
    assert DecimalFormat(max=value).try_read("-1") is None
    infinity = _held_decimal(_CountedInt(1), _CountedStr("0"), _CountedStr("F"))
    assert not DecimalFormat.STANDARD.is_writable(infinity)
    assert _ASKED == []


class _LookupDecimal(Decimal):
    # The slots of the ``decimal`` written in Python, and the methods of both builds.
    def __getattribute__(self, name: str) -> Any:
        lies: dict[str, Any] = {"_sign": 0, "_int": "666", "_exp": 0, "_is_special": False}
        if name in lies:
            return lies[name]
        if name in ("as_tuple", "is_nan", "is_infinite", "is_zero", "is_signed", "adjusted"):
            raise AssertionError(f"the subclass's {name} was asked")
        return super().__getattribute__(name)


def test_a_decimal_is_read_by_what_it_holds_in_either_build() -> None:
    # Run again by ``tests/pure_decimal.py`` with the ``decimal`` written in Python.
    value = _LookupDecimal("-1.5")
    assert DecimalFormat.STANDARD.write(value) == "-1.5"
    assert DecimalFormat(max=0).is_writable(value)
    assert ComplexFormat.STANDARD.write_value(value, _LookupDecimal("2E+3")) == "-1.5+2e+3i"
    assert ComplexFormat.STANDARD.write(Complex(value, value)) == "-1.5-1.5i"
    assert DecimalWriter(max_fraction_digits=0).write(value) == "-2"
    assert DecimalFormat(max=_LookupDecimal("1.5")).try_read("100") is None
    assert DecimalFormat(max=_LookupDecimal("1.5")).read("1.5") == Decimal("1.5")
    assert DecimalFormat.STANDARD.try_read("1") is not None
    for special in ("NaN", "-Infinity"):
        assert not DecimalFormat.STANDARD.is_writable(_LookupDecimal(special))


def test_the_slots_read_are_the_classes_own_on_this_python() -> None:
    # Each build CI runs keeps a ``Fraction``'s terms, and the ``decimal`` written in Python its
    # parts, in slots, whose descriptors read the object and call nothing of a subclass's.
    for name in ("_numerator", "_denominator"):
        assert type(Fraction.__dict__[name]).__name__ == "member_descriptor"
    if "_int" in Decimal.__dict__:
        for name in ("_sign", "_int", "_exp"):
            assert type(Decimal.__dict__[name]).__name__ == "member_descriptor"
    else:
        assert type(Decimal.__dict__["as_tuple"]).__name__ == "method_descriptor"
