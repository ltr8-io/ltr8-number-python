"""What the library publishes, so that a name is added or removed only on purpose."""

import copy
import inspect
import pickle
from collections.abc import Callable, Iterator
from decimal import Decimal
from fractions import Fraction
from typing import Any, get_args, get_type_hints

import ltr8
import ltr8.number as library
from ltr8.number import (
    ComplexFormat,
    DecimalFormat,
    FloatFormat,
    IntegerFormat,
    NumberGrammar,
    RationalFormat,
)

# These are types of types, and have no name of their own to be shown or pickled by.
ALIASES = {
    "Constraint",
    "Limit",
    "NumberForm",
    "Radix",
    "Reason",
    "Rounding",
    "Sign",
    "TextReason",
    "Width",
}
FORMATS = (IntegerFormat, DecimalFormat, FloatFormat, RationalFormat, ComplexFormat)
GRAMMAR = [
    "allow_leading_point",
    "allow_leading_zeros",
    "allow_plus_sign",
    "allow_radix_prefixes",
    "allow_separators",
    "allow_special_values",
    "max_decimal_integer_digits",
    "max_fraction_digits",
    "max_integer_digits",
    "max_length",
    "min_length",
    "refuse_exponent",
]
BOUNDS = ["exclusive_max", "exclusive_min", "max", "min", "multiple_of", "size"]
SHARED = [
    "DEFAULT_READ_REFUSAL",
    "DEFAULT_WRITE_REFUSAL",
    "ReadRefusal",
    "STANDARD",
    "WriteRefusal",
    "is_valid",
    "is_writable",
    "is_writable_str",
    "read",
    "read_str",
    "try_read",
    "try_read_str",
    "write",
    "write_str",
]

FORMS = {
    "BasedIntegerForm": ["digits", "radix", "sign", "to_decimal", "to_float", "value"],
    "ComplexForm": ["imag", "imag_sign", "real", "real_sign", "to_complex"],
    "FloatForm": [
        "exponent",
        "exponent_sign",
        "fraction",
        "integer",
        "scale",
        "sign",
        "to_decimal",
        "to_float",
        "unscaled",
    ],
    "IntegerForm": ["digits", "sign", "to_decimal", "to_float", "value"],
    "RationalForm": ["denominator", "numerator", "sign", "to_fraction"],
    "SpecialValueForm": ["sign", "special", "to_float"],
}


def _public(value: object) -> list[str]:
    return [name for name in dir(value) if not name.startswith("_")]


def test_publishes_these_names() -> None:
    assert library.__all__ == sorted(
        [
            *FORMS,
            "Complex",
            "ComplexFormat",
            "Constraint",
            "DecimalFormat",
            "DecimalWriter",
            "FloatFormat",
            "IntegerFormat",
            "IntegerSize",
            "Limit",
            "NumberConstraintError",
            "NumberLimitError",
            "NumberParserError",
            "NumberForm",
            "NumberGrammar",
            "NumberSyntaxError",
            "NumberTextError",
            "Radix",
            "RationalFormat",
            "Reason",
            "Rounding",
            "Sign",
            "TextReason",
            "Width",
            "format_float",
        ]
    )


def test_publishes_these_members() -> None:
    for name, members in FORMS.items():
        assert _public(getattr(library, name)) == members
    assert _public(library.Complex) == ["imag", "real"]
    reads = [
        "is_valid",
        "parse",
        "parse_complex",
        "parse_rational",
        "scan",
        "try_parse",
        "try_parse_complex",
        "try_parse_rational",
        "try_scan",
    ]
    assert _public(NumberGrammar) == sorted([*reads, *GRAMMAR])
    own = {
        IntegerFormat: [
            *BOUNDS,
            "allow_integral_decimals",
            "read_int64",
            "read_uint64",
            "try_read_int64",
            "try_read_uint64",
        ],
        DecimalFormat: BOUNDS,
        FloatFormat: [
            *BOUNDS,
            "is_valid_hex_float",
            "read_hex_float",
            "refuse_overflow",
            "try_read_hex_float",
            "width",
        ],
        RationalFormat: ["is_writable_value", "read_value", "try_read_value", "write_value"],
        ComplexFormat: ["is_writable_value", "read_value", "try_read_value", "write_value"],
    }
    for fmt, members in own.items():
        assert _public(fmt) == sorted([*SHARED, *GRAMMAR, *members]), fmt.__name__
    assert _public(library.IntegerSize) == ["bits", "greatest", "least", "signed"]
    assert _public(library.DecimalWriter) == [
        "max_fraction_digits",
        "max_integer_digits",
        "min_fraction_digits",
        "rounding",
        "write",
    ]


def _reads(owner: type) -> list[str]:
    return [
        name
        for name in _public(owner)
        if name.startswith(
            ("read", "try_read", "parse", "try_parse", "scan", "try_scan", "is_valid")
        )
        and name not in ("read_value", "try_read_value")
    ]


def test_every_read_takes_a_text_and_its_range() -> None:
    for owner in (NumberGrammar, *FORMATS):
        for name in _reads(owner):
            parameters = inspect.signature(getattr(owner, name)).parameters
            assert list(parameters) == ["self", "text", "pos", "endpos"], name
            # A text is passed by its place alone, so that its name is no promise.
            assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY, name
            assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD, name
            assert parameters["endpos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD, name


def test_is_named_where_a_caller_imports_it() -> None:
    for name in library.__all__:
        value: Any = getattr(library, name)
        if name not in ALIASES:
            assert value.__module__ == "ltr8.number"
            assert pickle.loads(pickle.dumps(value)) is value
            assert inspect.getdoc(value)


def test_format_float_takes_its_value_by_place_alone() -> None:
    (value,) = inspect.signature(library.format_float).parameters.values()
    assert value.kind is inspect.Parameter.POSITIONAL_ONLY


def _functions(owner: type) -> Iterator[Callable[..., Any]]:
    for base in owner.__mro__:
        if base.__module__.partition(".")[0] == "ltr8":
            for member in vars(base).values():
                if isinstance(member, property):
                    assert member.fget is not None
                    yield member.fget
                elif inspect.isfunction(member):
                    yield member


def test_every_type_hint_resolves() -> None:
    # A class is looked up in the module it is named in, which is not the one it is written in.
    # What reads hints, to make a converter or a schema of a class, fails on one it cannot find.
    for name in library.__all__:
        value: Any = getattr(library, name)
        if inspect.isclass(value):
            get_type_hints(value, include_extras=True)
            for function in _functions(value):
                get_type_hints(function)
        elif name not in ALIASES:
            get_type_hints(value)
    assert get_type_hints(library.Complex) == {"real": Decimal, "imag": Decimal}
    assert get_type_hints(library.NumberSyntaxError)["reason"] == library.Reason
    assert get_type_hints(library.NumberConstraintError)["constraint"] == library.Constraint
    assert get_type_hints(library.NumberConstraintError)["bound"] == int | None
    assert get_type_hints(library.NumberConstraintError)["count"] == int | None
    assert get_type_hints(library.NumberTextError)["reason"] == library.TextReason
    assert get_type_hints(library.NumberLimitError)["limit"] == library.Limit
    assert get_type_hints(library.NumberLimitError)["bound"] is int
    assert get_type_hints(library.NumberLimitError)["index"] == int | None
    assert get_type_hints(library.IntegerForm)["sign"] == library.Sign | None
    assert get_type_hints(library.BasedIntegerForm)["radix"] == library.Radix


def test_names_the_values_a_caller_may_meet() -> None:
    assert get_args(library.Reason) == (
        "CHARACTER",
        "END",
        "DECIMAL",
        "SPECIAL_VALUE",
        "NAN",
        "INFINITY",
    )
    assert get_args(library.TextReason) == ("WIDTH",)
    assert get_args(library.Width) == ("binary64", "binary32")
    assert get_args(library.Rounding) == ("half_even", "half_away_from_zero")
    assert get_args(library.Limit) == ("EXPONENT", "RANGE")
    assert get_args(library.Constraint) == (
        "MIN_LENGTH",
        "MAX_LENGTH",
        "REFUSE_OVERFLOW",
        "SIZE",
        "MIN",
        "EXCLUSIVE_MIN",
        "MAX",
        "EXCLUSIVE_MAX",
        "MULTIPLE_OF",
        "MAX_INTEGER_DIGITS",
    )
    assert get_args(library.Sign) == ("+", "-")
    assert get_args(library.Radix) == (16, 8, 2)


def test_is_published_in_a_namespace_package() -> None:
    # Another distribution publishes its own module under ltr8, which a regular package would
    # shadow.
    assert getattr(ltr8, "__file__", None) is None
    assert ltr8.__spec__ is not None
    assert ltr8.__spec__.submodule_search_locations is not None


def test_binds_each_host_type_by_its_hints_alone() -> None:
    """
    The reads of the shape ``(text, /, pos, endpos) -> T`` and the writes ``(T) -> str``, found by
    their hints and no table of names, the checks and the quiet reads left out. Where two reads
    answer one type, the one named for the library's type comes first, and is the one a binder
    takes.
    """
    found: dict[type, dict[Any, list[str]]] = {}
    writes: dict[type, dict[Any, list[str]]] = {}
    for fmt in FORMATS:
        for name in _public(fmt):
            if name.startswith(("try_", "is_")):
                continue
            member = getattr(fmt, name)
            if not inspect.isfunction(member):
                continue
            parameters = list(inspect.signature(member).parameters)
            hints = get_type_hints(member)
            if parameters == ["self", "text", "pos", "endpos"] and hints["text"] is str:
                found.setdefault(fmt, {}).setdefault(hints["return"], []).append(name)
            elif len(parameters) == 2 and hints.get("return") is str:
                writes.setdefault(fmt, {}).setdefault(hints[parameters[1]], []).append(name)
    assert found == {
        IntegerFormat: {int: ["read", "read_int64", "read_uint64"], str: ["read_str"]},
        DecimalFormat: {Decimal: ["read"], str: ["read_str"]},
        FloatFormat: {float: ["read", "read_hex_float"], str: ["read_str"]},
        RationalFormat: {Fraction: ["read"], str: ["read_str"]},
        ComplexFormat: {library.Complex: ["read"], str: ["read_str"]},
    }
    assert writes == {
        IntegerFormat: {int: ["write"], str: ["write_str"]},
        DecimalFormat: {Decimal: ["write"], str: ["write_str"]},
        FloatFormat: {float: ["write"], str: ["write_str"]},
        RationalFormat: {Fraction: ["write"], str: ["write_str"]},
        ComplexFormat: {library.Complex: ["write"], str: ["write_str"]},
    }


class _Mine:
    """A type of the test's own, bound through the value function and the write of the parts."""

    def __init__(self, first: object, second: object) -> None:
        self.parts = (first, second)


def test_binds_a_type_of_its_own_through_the_value_function() -> None:
    rational = RationalFormat.STANDARD
    mine = rational.read_value("6/4", _Mine)
    assert mine.parts == (6, 4)
    assert rational.write_value(*mine.parts) == "6/4"
    complex_ = ComplexFormat.STANDARD
    mine = complex_.read_value("1.50-2i", _Mine)
    assert mine.parts == (Decimal("1.50"), Decimal("-2"))
    assert complex_.write_value(*mine.parts) == "1.50-2i"


def _public_classes() -> Iterator[type]:
    for name in library.__all__:
        value = getattr(library, name)
        if inspect.isclass(value):
            yield value
            for member_name, member in vars(value).items():
                if not member_name.startswith("_") and inspect.isclass(member):
                    yield member


def test_every_public_class_names_the_package_and_is_found_by_its_name() -> None:
    found = list(_public_classes())
    nested = [kind for kind in found if "." in kind.__qualname__]
    assert len(nested) == 2 * len(FORMATS)
    for kind in found:
        assert kind.__module__ == "ltr8.number", kind
        owner: Any = library
        for part in kind.__qualname__.split("."):
            owner = getattr(owner, part)
        assert owner is kind
        assert pickle.loads(pickle.dumps(kind)) is kind
        assert copy.copy(kind) is kind
        assert copy.deepcopy(kind) is kind
    for fmt in FORMATS:
        shown = str(inspect.signature(fmt))
        assert "ltr8.number._" not in shown, shown
        assert "ltr8.number.IntegerSize" in shown or fmt in (RationalFormat, ComplexFormat)
        for protocol in (fmt.ReadRefusal, fmt.WriteRefusal):
            for name, member in vars(protocol).items():
                if inspect.isfunction(member) and not name.startswith("_"):
                    hints = get_type_hints(member)
                    assert hints["fmt"] is fmt
                    assert hints["return"] is Exception
    # The library's own refusals are of classes that are not public.
    for fmt in FORMATS:
        assert type(fmt.DEFAULT_READ_REFUSAL).__name__ not in library.__all__
        assert repr(fmt.DEFAULT_READ_REFUSAL) == f"{fmt.__name__}.DEFAULT_READ_REFUSAL"
        assert pickle.loads(pickle.dumps(fmt.DEFAULT_WRITE_REFUSAL)) is fmt.DEFAULT_WRITE_REFUSAL
        assert fmt() == fmt.STANDARD
        assert pickle.loads(pickle.dumps(fmt.STANDARD)) == fmt.STANDARD
