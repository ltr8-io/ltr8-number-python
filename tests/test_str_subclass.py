"""A text that is an instance of a subclass of ``str`` is read as the ``str`` it is."""

from typing import Any

import pytest

from ltr8.number import (
    ComplexFormat,
    DecimalFormat,
    FloatFormat,
    IntegerFormat,
    IntegerSize,
    NumberConstraintError,
    NumberGrammar,
    NumberLimitError,
    NumberSyntaxError,
    RationalFormat,
)


def _overridden() -> type[str]:
    """
    A ``str`` subclass that overrides every method of ``str`` that it can. Each says what is not so
    or raises, so that a library that runs one of them is seen: ``Markup`` overrides several.
    """

    def raises(name: str) -> Any:
        def method(self: str, *given: Any, **keywords: Any) -> Any:
            raise AssertionError(f"the subclass's {name} was run")

        return method

    kept = {
        "__new__", "__init__", "__class__", "__getattribute__", "__init_subclass__",
        "__subclasshook__", "__dir__", "__sizeof__", "__reduce__", "__reduce_ex__",
        "__getnewargs__", "__setattr__", "__delattr__", "__doc__", "__str__", "__eq__",
        "__ne__", "__hash__", "__repr__", "__len__", "__getitem__", "__format__", "isascii",
    }  # fmt: skip
    members = {
        name: raises(name) for name in dir(str) if name not in kept and callable(getattr(str, name))
    }
    members["isascii"] = lambda self: True
    members["__len__"] = lambda self: 0
    members["__getitem__"] = lambda self, key: (
        "X" if isinstance(key, int) else "X" * len(range(*key.indices(10)))
    )
    members["__repr__"] = lambda self: "<Odd>"
    members["__str__"] = lambda self: "<Odd>"
    members["__format__"] = lambda self, spec: "<Odd>"
    members["__eq__"] = lambda self, other: True
    members["__hash__"] = lambda self: 0
    return type("Odd", (str,), members)


Odd = _overridden()
GRAMMARS = [
    NumberGrammar(),
    NumberGrammar(min_length=5),
    NumberGrammar(max_length=8),
    NumberGrammar(max_integer_digits=2, max_fraction_digits=2, allow_separators=True),
    NumberGrammar(allow_plus_sign=True, max_decimal_integer_digits=1),
]


TEXTS = [
    *("1.5", "-12e3", "", "1.", "1$", "é" * 100, "é", "1" * 129, "\ud800", "1é", "123", "1.234"),
    *("12.5e3", "1_2_3", "+.nan", ".inf", "-.infinity", "-1/20", "1+2i", "+1", "0x1p3"),
]


def _verdict(read: Any, text: str, *where: int) -> object:
    try:
        return ("ok", repr(read(text, *where)))
    except NumberSyntaxError as error:
        return ("syntax", error.reason, error.index, str(error))
    except NumberConstraintError as error:
        return ("constraint", error.args)
    except NumberLimitError as error:
        return ("limit", error.args)


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("text", TEXTS)
def test_every_read_answers_for_a_subclass_as_for_a_str(grammar: NumberGrammar, text: str) -> None:
    odd = Odd(text)
    for name in ("parse", "try_parse", "scan", "try_scan", "parse_rational"):
        read = getattr(grammar, name)
        assert _verdict(read, odd) == _verdict(read, text), name
    assert grammar.is_valid(odd) is grammar.is_valid(text)
    # In a part of a larger text.
    placed, larger = Odd("[" + text + "]"), "[" + text + "]"
    where = (1, 1 + len(text))
    for name in ("parse", "try_parse", "scan", "try_scan"):
        read = getattr(grammar, name)
        assert _verdict(read, placed, *where) == _verdict(read, larger, *where), name


def test_a_hundred_and_twenty_nine_characters_are_refused_for_their_length() -> None:
    with pytest.raises(NumberConstraintError) as caught:
        NumberGrammar().parse(Odd("é" * 129))
    assert caught.value.constraint == "MAX_LENGTH"
    with pytest.raises(NumberConstraintError) as shorter:
        NumberGrammar(min_length=5).parse(Odd("é"))
    assert shorter.value.constraint == "MIN_LENGTH"


def test_a_subclass_that_says_its_length_is_nothing_is_read_whole() -> None:
    assert len(Odd("1.5")) == 0
    assert NumberGrammar().is_valid(Odd("1.5"))
    assert NumberGrammar().try_parse(Odd("1.5")) is not None


def test_a_text_of_two_octet_characters_is_as_long_as_its_code_points_against_a_minimum() -> None:
    # Three characters are three code points, which is not fewer than three: the text is refused for
    # its first character, and not for its length, as a ``str`` and as a subclass.
    for text in ("\u00e9\u00e9\u00e9", Odd("\u00e9\u00e9\u00e9")):
        with pytest.raises(NumberSyntaxError) as caught:
            NumberGrammar(min_length=3).parse(text)
        assert caught.value.reason == "CHARACTER"
        with pytest.raises(NumberConstraintError) as shorter:
            NumberGrammar(min_length=4).parse(text)
        assert shorter.value.constraint == "MIN_LENGTH"


FORMATS: list[Any] = [
    IntegerFormat(max=10),
    IntegerFormat(size=IntegerSize(bits=8, signed=False)),
    DecimalFormat(),
    FloatFormat(allow_special_values=True),
    FloatFormat(width="binary32", max_length=8),
    RationalFormat(),
    ComplexFormat(),
]


@pytest.mark.parametrize("fmt", FORMATS, ids=repr)
@pytest.mark.parametrize(
    "text", ["1.5", "12", "-3", "", "1$", "1/2", "2i", ".inf", "1" * 129, "1e6145"]
)
def test_every_read_of_a_format_answers_for_a_subclass_as_for_a_str(fmt: Any, text: str) -> None:
    odd = Odd(text)
    reads = ["read", "try_read", "read_str", "try_read_str", "is_valid", "write_str"]
    reads += ["is_writable_str"]
    reads += [
        name for name in ("read_int64", "read_uint64", "read_hex_float") if hasattr(fmt, name)
    ]
    for name in reads:
        read = getattr(fmt, name)
        assert _verdict(read, odd) == _verdict(read, text), name
    for name in ("read_str", "write_str", "try_read_str"):
        answer = getattr(fmt, name)(odd) if fmt.is_valid(text) else None
        if answer is not None:
            # The text as given, as a plain ``str``.
            assert type(answer) is str
            assert str.__eq__(answer, text)
    placed, larger = Odd("[" + text + "]"), "[" + text + "]"
    where = (1, 1 + len(text))
    for name in ("read", "try_read", "read_str"):
        read = getattr(fmt, name)
        assert _verdict(read, placed, *where) == _verdict(read, larger, *where), name
