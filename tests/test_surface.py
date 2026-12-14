"""What the library publishes, so that a name is added or removed only on purpose."""

import inspect
import pickle
from typing import Any

import ltr8
import ltr8.number as library
from ltr8.number import NumberGrammar, NumberParser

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
            "NumberConstraintError",
            "NumberError",
            "NumberForm",
            "NumberGrammar",
            "NumberParser",
            "NumberSyntaxError",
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


def test_is_named_where_a_caller_imports_it() -> None:
    for name in library.__all__:
        value: Any = getattr(library, name)
        if name != "NumberForm":
            assert value.__module__ == "ltr8.number"
            assert pickle.loads(pickle.dumps(value)) is value
            assert inspect.getdoc(value)


def test_is_published_in_a_namespace_package() -> None:
    # Another distribution publishes its own module under ltr8, which a regular package would
    # shadow.
    assert getattr(ltr8, "__file__", None) is None
    assert ltr8.__spec__ is not None
    assert ltr8.__spec__.submodule_search_locations is not None
