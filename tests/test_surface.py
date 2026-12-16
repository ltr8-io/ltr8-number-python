"""What the library publishes, so that a name is added or removed only on purpose."""

import inspect
import pickle
from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any, get_args, get_type_hints

import ltr8
import ltr8.number as library
from ltr8.number import NumberGrammar, NumberParser

# These are types of types, and have no name of their own to be shown or pickled by.
ALIASES = {"Constraint", "Limit", "NumberForm", "Radix", "Reason", "Sign"}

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
            "Constraint",
            "Limit",
            "NumberConstraintError",
            "NumberLimitError",
            "NumberParserError",
            "NumberForm",
            "NumberGrammar",
            "NumberParser",
            "NumberSyntaxError",
            "Radix",
            "Reason",
            "Sign",
            "format_float",
        ]
    )


def test_publishes_these_members() -> None:
    for name, members in FORMS.items():
        assert _public(getattr(library, name)) == members
    assert _public(library.Complex) == ["imag", "real"]
    assert _public(NumberGrammar) == [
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
    types = ["decimal", "float", "float32", "hex_float", "hex_float32", "int", "int64"]
    reads = [f"parse_{name}" for name in types]
    assert _public(NumberParser) == [*reads, *(f"try_{name}" for name in reads)]


def test_every_read_takes_a_text_and_its_range() -> None:
    for owner in (NumberGrammar, NumberParser):
        for name in _public(owner):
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
    assert get_type_hints(library.NumberLimitError)["limit"] == library.Limit
    assert get_type_hints(library.NumberLimitError)["bound"] is int
    assert get_type_hints(library.NumberLimitError)["index"] == int | None
    assert get_type_hints(library.IntegerForm)["sign"] == library.Sign | None
    assert get_type_hints(library.BasedIntegerForm)["radix"] == library.Radix


def test_names_the_values_a_caller_may_meet() -> None:
    assert get_args(library.Reason) == ("CHARACTER", "END", "DECIMAL", "SPECIAL_VALUE")
    assert get_args(library.Limit) == ("EXPONENT", "RANGE")
    assert get_args(library.Constraint) == (
        "MIN_LENGTH",
        "MAX_LENGTH",
        "REFUSE_OVERFLOW",
        "MIN",
        "EXCLUSIVE_MIN",
        "MAX",
        "EXCLUSIVE_MAX",
        "MULTIPLE_OF",
    )
    assert get_args(library.Sign) == ("+", "-")
    assert get_args(library.Radix) == (16, 8, 2)


def test_is_published_in_a_namespace_package() -> None:
    # Another distribution publishes its own module under ltr8, which a regular package would
    # shadow.
    assert getattr(ltr8, "__file__", None) is None
    assert ltr8.__spec__ is not None
    assert ltr8.__spec__.submodule_search_locations is not None
