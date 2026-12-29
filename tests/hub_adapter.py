"""
ltr8-number's adapter to the reader of its hub's suite (``tests/hub/``): the one place the
library's names meet the suite's. ``tests/test_hub_suite.py`` runs the shared tests through it.
"""

import math
import re
import struct
from collections.abc import Callable, Mapping
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import ltr8.number as package
from ltr8.number import (
    BasedIntegerForm,
    Complex,
    ComplexForm,
    ComplexFormat,
    DecimalFormat,
    DecimalWriter,
    FloatForm,
    FloatFormat,
    IntegerForm,
    IntegerFormat,
    IntegerSize,
    NumberConstraintError,
    NumberGrammar,
    NumberLimitError,
    NumberSyntaxError,
    NumberTextError,
    RationalForm,
    RationalFormat,
    SpecialValueForm,
    format_float,
)
from tests.hub.suite import (
    ABSENT,
    Adapter,
    Calls,
    Case,
    Counts,
    FormatAdapter,
    Handed,
    Json,
    Listing,
    Options,
    PortRefusal,
    Read,
    RefusalKind,
    Shape,
    Write,
    WriteText,
    recorded,
)

ROOT = Path(__file__).resolve().parent.parent
PIN = (ROOT / "SUITE_PIN").read_text(encoding="ascii").strip()
_LARGEST = 2**53 - 1
_BOUNDS = ("min", "exclusive_min", "max", "exclusive_max", "multiple_of")
# IEEE 754 decimal128's ends of the exponent of a decimal's leading digit (Typed reads).
_ETINY = -6176
_EMAX = 6144


# ── the shapes of the README ─────────────────────────────────────────────────────────────────


def _int(value: Any) -> bool:
    return type(value) is int and abs(value) <= _LARGEST


def _bool(value: Any) -> bool:
    return type(value) is bool


def _matching(pattern: str) -> Shape:
    expression = re.compile(pattern)
    return lambda value: isinstance(value, str) and expression.fullmatch(value) is not None


_INTEGER = _matching(r"-?(?:0|[1-9][0-9]*)")
_POSITIVE = _matching(r"[1-9][0-9]*")
_BITS64 = _matching(r"[0-9a-f]{16}")
_BITS32 = _matching(r"[0-9a-f]{8}")
_BOUND = _matching(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?")
_TEXT = _matching(r"[^\x00]*")


def _object(required: Mapping[str, Shape], optional: Mapping[str, Shape] | None = None) -> Shape:
    """An object of those keys, each of its shape, the optional ones present or not."""
    more = optional or {}

    def shape(value: Any) -> bool:
        return (
            isinstance(value, dict)
            and set(required) <= value.keys() <= set(required) | set(more)
            and all({**required, **more}[key](item) for key, item in value.items())
        )

    return shape


def _either(*shapes: Shape) -> Shape:
    return lambda value: any(shape(value) for shape in shapes)


_SIGN = _matching(r"[-+]")
_NUMBER_FORMS: dict[str, Shape] = {
    "integer": _object({"kind": _TEXT, "digits": _TEXT, "value": _INTEGER}, {"sign": _SIGN}),
    "based-integer": _object(
        {"kind": _TEXT, "radix": _int, "digits": _TEXT, "value": _INTEGER}, {"sign": _SIGN}
    ),
    "float": _object(
        {"kind": _TEXT, "unscaled": _INTEGER, "scale": _int},
        {
            "sign": _SIGN,
            "integer": _TEXT,
            "fraction": _TEXT,
            "exponent": _TEXT,
            "exponent_sign": _SIGN,
        },
    ),
    "special-value": _object(
        {"kind": _TEXT, "special": _matching("nan|infinity")}, {"sign": _SIGN}
    ),
}


def _number_form_shape(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and value.get("kind") in _NUMBER_FORMS
        and _NUMBER_FORMS[value["kind"]](value)
    )


_DECIMAL = _object({"unscaled": _INTEGER, "exponent": _INTEGER})
_RATIONAL = _either(
    # A form read, its terms as written; or the terms a write is given.
    _object({"numerator": _TEXT, "denominator": _TEXT}, {"sign": _SIGN}),
    _object({"numerator": _INTEGER, "denominator": _POSITIVE}),
)
_COMPLEX = _either(
    _object(
        {},
        {"real_sign": _SIGN, "real": _TEXT, "imaginary_sign": _SIGN, "imaginary": _TEXT},
    ),
    _object({"real": _DECIMAL, "imaginary": _DECIMAL}),
)

_SWITCHES = (
    "allow_plus_sign",
    "allow_leading_point",
    "allow_separators",
    "allow_radix_prefixes",
    "allow_special_values",
    "allow_leading_zeros",
    "refuse_exponent",
)
_DIGITS = ("max_integer_digits", "max_decimal_integer_digits", "max_fraction_digits")
_LENGTHS = frozenset({"min_length", "max_length"})
_GRAMMAR: dict[str, Shape] = {
    **dict.fromkeys(_SWITCHES, _bool),
    **dict.fromkeys(_DIGITS, _int),
    "min_length": _int,
    "max_length": _int,
}
_SIZE = _object({"bits": _int, "signed": _bool})
_TYPED: dict[str, Shape] = {**_GRAMMAR, **dict.fromkeys(_BOUNDS, _BOUND), "size": _SIZE}
_MALFORMED = {"CHARACTER": True, "END": True, "NAN": True, "INFINITY": True}
_DIGIT_BOUNDS = dict.fromkeys(_DIGITS, "CHARACTER")


def _grammar_listing(value: Shape, **more: Any) -> Listing:
    return Listing(
        options=_GRAMMAR,
        reasons=_MALFORMED,
        constraints=_LENGTHS,
        value=value,
        defaults=frozenset({"max_length"}),
        text_constraints=_LENGTHS,
        digit_bounds=_DIGIT_BOUNDS,
        **more,
    )


def _typed_listing(value: Shape, reasons: tuple[str, ...], switch: str, **more: Any) -> Listing:
    """A typed read's listing: of an integer, its size and integral decimals; of a float,
    ``refuse_overflow``, which holds by its rule where a case does not set it, and which with the
    step judges the text (A float); of a decimal, its integral decimals and the limit."""
    options: dict[str, Shape] = {**_TYPED, switch: _bool}
    constraints = {*_LENGTHS, *_BOUNDS}
    text_constraints = set(_LENGTHS)
    defaults = {"max_length"}
    if switch == "refuse_overflow":
        constraints.add("refuse_overflow")
        text_constraints |= {"refuse_overflow", "multiple_of"}
        defaults.add("refuse_overflow")
    elif more.pop("sized", False):
        constraints.add("size")
    return Listing(
        options=options,
        reasons={**_MALFORMED, **dict.fromkeys(reasons, True)},
        constraints=frozenset(constraints | set(more.pop("limits_as_constraints", ()))),
        value=value,
        defaults=frozenset(defaults),
        text_constraints=frozenset(text_constraints),
        digit_bounds=_DIGIT_BOUNDS,
        **more,
    )


_INTEGERS = ("SPECIAL_VALUE", "DECIMAL")
LISTINGS = {
    "number": _grammar_listing(_number_form_shape),
    "scan": Listing(
        options=_GRAMMAR,
        reasons=_MALFORMED,
        constraints=frozenset(),
        value=_object({"end": _int}),
        digit_bounds=_DIGIT_BOUNDS,
    ),
    "rational": Listing(
        options=_GRAMMAR,
        reasons={**_MALFORMED, "SPECIAL_VALUE": True},
        constraints=_LENGTHS,
        value=_RATIONAL,
        defaults=frozenset({"max_length"}),
        writes_value=True,
        text_constraints=_LENGTHS,
        digit_bounds=_DIGIT_BOUNDS,
    ),
    "complex": Listing(
        options=_GRAMMAR,
        reasons={**_MALFORMED, "SPECIAL_VALUE": True},
        constraints=_LENGTHS,
        value=_COMPLEX,
        defaults=frozenset({"max_length"}),
        writes=True,
        writes_value=True,
        text_constraints=_LENGTHS,
        digit_bounds=_DIGIT_BOUNDS,
    ),
    "hex-float": _typed_listing(_BITS64, ("SPECIAL_VALUE",), "refuse_overflow"),
    "hex-float32": _typed_listing(_BITS32, ("SPECIAL_VALUE",), "refuse_overflow"),
    "binary32": _typed_listing(
        _BITS32,
        (),
        "refuse_overflow",
        writes=True,
        writes_value=True,
        exact_bounds=frozenset({"multiple_of"}),
        unbroken=frozenset({"refuse_overflow"}),
    ),
    "int64": _typed_listing(
        _INTEGER,
        (*_INTEGERS, "RANGE"),
        "allow_integral_decimals",
        writes=True,
        writes_value=True,
        limits=frozenset({"RANGE"}),
        sized=True,
    ),
    "uint64": _typed_listing(
        _INTEGER,
        (*_INTEGERS, "RANGE"),
        "allow_integral_decimals",
        writes=True,
        writes_value=True,
        limits=frozenset({"RANGE"}),
        sized=True,
    ),
    "integer": _typed_listing(
        _INTEGER,
        _INTEGERS,
        "allow_integral_decimals",
        writes=True,
        writes_value=True,
        two_unit_lengths=frozenset({"max_length"}),
        sized=True,
    ),
    "binary64": _typed_listing(
        _BITS64,
        (),
        "refuse_overflow",
        writes=True,
        writes_value=True,
        exact_bounds=frozenset({"multiple_of"}),
        unbroken=frozenset({"refuse_overflow"}),
    ),
    "decimal": _typed_listing(
        _DECIMAL,
        ("SPECIAL_VALUE",),
        "allow_integral_decimals",
        writes=True,
        writes_value=True,
        limits=frozenset({"exponent"}),
        limits_as_constraints=("exponent",),
    ),
    "binary64-text": Listing(
        options={},
        reasons={},
        constraints=frozenset(),
        value=_BITS64,
        writes_value=True,
        reads_text=False,
    ),
    "decimal-text": Listing(
        options={
            "max_fraction_digits": _int,
            "min_fraction_digits": _int,
            "rounding": _matching("half_even|half_away_from_zero"),
            "max_integer_digits": _int,
        },
        reasons={},
        constraints=frozenset({"max_integer_digits"}),
        value=_DECIMAL,
        writes_value=True,
        reads_text=False,
        writer_options=frozenset(
            {"max_fraction_digits", "min_fraction_digits", "rounding", "max_integer_digits"}
        ),
    ),
}


# ── the values ───────────────────────────────────────────────────────────────────────────────


def _whole(text: Json) -> int:
    """The integer of a decimal string of the case's, of any number of digits, built by the
    adapter whatever ``sys.set_int_max_str_digits`` holds, a piece of 256 digits at a time."""
    if not isinstance(text, str) or not re.fullmatch(r"-?[0-9]+", text):
        raise AssertionError(f"no decimal string, {text!a}")
    digits = text.removeprefix("-")
    whole = 0
    for at in range(0, len(digits), 256):
        piece = digits[at : at + 256]
        whole = whole * 10 ** len(piece) + int(piece)
    return -whole if text.startswith("-") else whole


def _digits(whole: int) -> str:
    """The decimal string of an integer of any size, whatever ``sys.set_int_max_str_digits``
    holds, a piece of 256 digits at a time."""
    if type(whole) is not int:
        raise AssertionError(f"a {type(whole).__name__}, and not an int")
    magnitude, pieces = abs(whole), []
    while magnitude >= 10**256:
        magnitude, piece = divmod(magnitude, 10**256)
        pieces.append(f"{piece:0256d}")
    text = str(magnitude) + "".join(reversed(pieces))
    return f"-{text}" if whole < 0 else text


def _present(**parts: str | int | None) -> dict[str, Json]:
    return {name: part for name, part in parts.items() if part is not None}


def _number_form(value: Any) -> Json:
    """The case's fields of a form ``parse`` gives."""
    if type(value) is IntegerForm:
        return _present(
            kind="integer", sign=value.sign, digits=value.digits, value=_digits(value.value)
        )
    if type(value) is BasedIntegerForm:
        return _present(
            kind="based-integer",
            sign=value.sign,
            radix=value.radix,
            digits=value.digits,
            value=_digits(value.value),
        )
    if type(value) is FloatForm:
        return _present(
            kind="float",
            sign=value.sign,
            integer=value.integer,
            fraction=value.fraction,
            exponent=value.exponent,
            exponent_sign=value.exponent_sign,
            unscaled=_digits(value.unscaled),
            scale=value.scale,
        )
    if type(value) is SpecialValueForm:
        return _present(kind="special-value", sign=value.sign, special=value.special)
    raise AssertionError(f"a {type(value).__name__}, and no form of a number")


def _decimal_fields(value: Any) -> Json:
    """A decimal's ``unscaled`` and ``exponent``, a zero's unscaled value ``0`` of either sign."""
    if type(value) is not Decimal:
        raise AssertionError(f"a {type(value).__name__}, and not a Decimal")
    sign, digits, exponent = value.as_tuple()
    if not isinstance(exponent, int):
        raise AssertionError("a decimal that is no finite number")
    unscaled = "".join(map(str, digits)).lstrip("0") or "0"
    return {
        "unscaled": f"-{unscaled}" if sign and unscaled != "0" else unscaled,
        "exponent": str(exponent),
    }


def _decimal_of(fields: Mapping[str, Any]) -> Decimal:
    """The ``Decimal`` of an ``unscaled`` and an ``exponent``, made with no context."""
    unscaled = str(fields["unscaled"])
    digits = tuple(int(d) for d in unscaled.removeprefix("-"))
    return Decimal((int(unscaled.startswith("-")), digits, _whole(fields["exponent"])))


def _decimal_value(fields: Json) -> Decimal:
    if not isinstance(fields, dict):
        raise AssertionError("a decimal's fields that are no object")
    return _decimal_of(fields)


def _bits64(value: Any) -> Json:
    if type(value) is not float:
        raise AssertionError(f"a {type(value).__name__}, and not a float")
    return struct.pack(">d", value).hex()


def _bits32(value: Any) -> Json:
    if type(value) is not float:
        raise AssertionError(f"a {type(value).__name__}, and not a float")
    packed = struct.pack(">f", value)
    (held,) = struct.unpack(">f", packed)
    if held != value and not math.isnan(value):
        raise AssertionError("a float that no binary32 holds")
    return packed.hex()


def _float64(bits: Json) -> float:
    (value,) = struct.unpack(">d", bytes.fromhex(str(bits)))
    return float(value)


def _float32(bits: Json) -> float:
    (value,) = struct.unpack(">f", bytes.fromhex(str(bits)))
    return float(value)


def _integer_fields(value: Any) -> Json:
    if type(value) is not int:
        raise AssertionError(f"a {type(value).__name__}, and not an int")
    return _digits(value)


def _rational_fields(value: Any) -> Json:
    if type(value) is not Fraction:
        raise AssertionError(f"a {type(value).__name__}, and not a Fraction")
    return {"numerator": _digits(value.numerator), "denominator": _digits(value.denominator)}


def _complex_fields(value: Any) -> Json:
    if type(value) is not Complex:
        raise AssertionError(f"a {type(value).__name__}, and not a Complex")
    return {"real": _decimal_fields(value.real), "imaginary": _decimal_fields(value.imag)}


def _scan_fields(value: Any) -> Json:
    if type(value) is not int:
        raise AssertionError(f"a {type(value).__name__}, and not an end")
    return {"end": value}


# What a read of a form must give, of the case's form: each term or part as written, its digits
# read with the separators left out.


def _as_written(digits: str) -> int:
    return _whole(digits.replace("_", ""))


def _rational_terms(form: Mapping[str, Any]) -> tuple[int, int]:
    numerator = _as_written(form["numerator"])
    return (-numerator if form.get("sign") == "-" else numerator), _as_written(form["denominator"])


def _part(sign: str | None, magnitude: str | None) -> Decimal:
    """A part of a complex form, as ``decimal`` reads it: the sign applied, a zero clamped."""
    if magnitude is None:
        return Decimal((0, (0,), 0))
    value = _exact(("-" if sign == "-" else "") + magnitude.replace("_", ""))
    if not value:
        _, _, exponent = value.as_tuple()
        assert isinstance(exponent, int)
        return Decimal((0, (0,), min(max(exponent, _ETINY), 0)))
    return value


def _exact(text: str) -> Decimal:
    """The exact ``Decimal`` a decimal text writes, built of its digits: ``decimal`` in Python
    reads a text by ``int``, under the limit on digits that a process sets."""
    m = _DECIMAL_TEXT.fullmatch(text)
    if m is None:
        raise AssertionError(f"no decimal text, {text!a}")
    whole, fraction = m[1], m[2] or ""
    exponent = (_whole(m[3].removeprefix("+")) if m[3] else 0) - len(fraction)
    digits = (whole + fraction).lstrip("0") or "0"
    return Decimal((int(text.startswith("-")), tuple(int(d) for d in digits), exponent))


def _complex_parts(form: Mapping[str, Any]) -> tuple[Decimal, Decimal]:
    return (
        _part(form.get("real_sign"), form.get("real")),
        _part(form.get("imaginary_sign"), form.get("imaginary")),
    )


# ── the reads ────────────────────────────────────────────────────────────────────────────────


def _value_function(calls: Calls) -> tuple[Any, ...]:
    def value(*parts: Any) -> object:
        calls.append(parts)
        return parts

    return (value,)


def _through_calls(fields: Callable[[tuple[Any, ...]], Json]) -> Callable[[Any, Calls], Json]:
    def answer(result: Any, calls: Calls) -> Json:
        if len(calls) != 1 or result is not calls[0]:
            raise AssertionError(f"the value function was called {len(calls)} times")
        return fields(calls[0])

    return answer


def _through_str(result: Any, calls: Calls) -> Json:
    if type(result) is not str:
        raise AssertionError(f"read_str answered a {type(result).__name__}")
    return result


def _as_given(accepted: Json, text: str) -> Json:
    return text


def _rational_value(accepted: Json, text: str) -> Json:
    """A rational read reduced, as a ``Fraction`` holds it."""
    assert isinstance(accepted, dict)
    return _rational_fields(Fraction(*_rational_terms(accepted)))


def _rational_as_written(accepted: Json, text: str) -> Json:
    assert isinstance(accepted, dict)
    numerator, denominator = _rational_terms(accepted)
    return {"numerator": _digits(numerator), "denominator": _digits(denominator)}


def _terms_fields(parts: tuple[Any, ...]) -> Json:
    numerator, denominator = parts
    if type(numerator) is not int or type(denominator) is not int:
        raise AssertionError("a term that is no int")
    return {"numerator": _digits(numerator), "denominator": _digits(denominator)}


def _complex_value(accepted: Json, text: str) -> Json:
    assert isinstance(accepted, dict)
    real, imag = _complex_parts(accepted)
    return {"real": _decimal_fields(real), "imaginary": _decimal_fields(imag)}


def _parts_fields(parts: tuple[Any, ...]) -> Json:
    real, imag = parts
    return {"real": _decimal_fields(real), "imaginary": _decimal_fields(imag)}


def _reads(names: tuple[str, str, str | None], fields: Callable[[Any], Json]) -> list[Read]:
    raising, quiet, whether = names
    reads = [
        Read(raising, "raising", answer=lambda v, c: fields(v)),
        Read(quiet, "quiet", answer=lambda v, c: fields(v)),
    ]
    if whether is not None:
        reads.append(Read(whether, "whether"))
    return reads


_STR_READS = [
    Read("read_str", "raising", answer=_through_str, expected=_as_given),
    Read("try_read_str", "quiet", answer=_through_str, expected=_as_given),
]


# ── the spellings a write would write ────────────────────────────────────────────────────────


def _layout(digits: str, power: int, plain: bool) -> str:
    """ECMAScript's Number::toString of 0.d1...dk times 10^n, or its plain layout."""
    count = len(digits)
    if plain or count <= power <= 21:
        if power >= count:
            return digits + "0" * (power - count)
        if power > 0:
            return f"{digits[:power]}.{digits[power:]}"
        return f"0.{'0' * -power}{digits}"
    if 0 < power <= 21:
        return f"{digits[:power]}.{digits[power:]}"
    if -6 < power <= 0:
        return f"0.{'0' * -power}{digits}"
    rest = f".{digits[1:]}" if count > 1 else ""
    shown = power - 1
    return f"{digits[0]}{rest}e{'+' if shown >= 0 else '-'}{abs(shown)}"


def _shortest(value: float, binary32: bool) -> tuple[str, int]:
    """The fewest digits that read back to the float, and their power n, as 0.d1...dk times 10^n,
    from the host's own rounding: ``repr`` of a binary64, and of a binary32 the nearest digits of
    each count, the fewest that read back."""
    text = repr(abs(value))
    if binary32:
        text = next(
            each
            for each in (f"{abs(value):.{count - 1}e}" for count in range(1, 10))
            if _float32_of(float(each)) == abs(value)
        )
    _, held, exponent = Decimal(text).as_tuple()
    assert isinstance(exponent, int)
    digits = "".join(map(str, held)).rstrip("0")
    return digits, exponent + len(held)


def _float32_of(value: float) -> float:
    """The binary32 nearest a float, an infinity where it rounds past the greatest."""
    try:
        (held,) = struct.unpack(">f", struct.pack(">f", value))
    except OverflowError:
        return math.copysign(math.inf, value)
    return float(held)


def _float_text(value: float, binary32: bool, plain: bool) -> str:
    if math.isnan(value):
        return ".nan"
    if math.isinf(value):
        return ".inf" if value > 0 else "-.inf"
    if value == 0:
        return "-0" if math.copysign(1.0, value) < 0 else "0"
    digits, power = _shortest(value, binary32)
    return ("-" if value < 0 else "") + _layout(digits, power, plain)


def _decimal_text(value: Decimal, plain: bool) -> str:
    """The General Decimal Arithmetic's scientific string, lowercase with a signed exponent, or
    plain; a zero unsigned, of no power of ten above 0 and none below the clamp (Writing)."""
    sign, held, stated = value.as_tuple()
    if not isinstance(stated, int):
        raise AssertionError("a decimal that is no finite number")
    exponent = stated
    digits = "".join(map(str, held)).lstrip("0") or "0"
    if digits == "0":
        sign, exponent = 0, min(max(exponent, _ETINY), 0)
    minus = "-" if sign else ""
    adjusted = exponent + len(digits) - 1
    if plain or (exponent <= 0 and adjusted >= -6):
        if exponent >= 0:
            return minus + digits + "0" * exponent
        whole = len(digits) + exponent
        if whole > 0:
            return f"{minus}{digits[:whole]}.{digits[whole:]}"
        return f"{minus}0.{'0' * -whole}{digits}"
    rest = f".{digits[1:]}" if len(digits) > 1 else ""
    return f"{minus}{digits[0]}{rest}e{'+' if adjusted >= 0 else '-'}{abs(adjusted)}"


def _plain(case: Case) -> bool:
    return bool((case.options or {}).get("refuse_exponent"))


def _complex_text(fields: Json, plain: bool) -> str:
    """Both parts, as ``decimal`` writes each, joined by the imaginary part's sign (Writing)."""
    assert isinstance(fields, dict)
    real = _decimal_value(fields["real"])
    imag = _decimal_value(fields["imaginary"])
    sign = "-" if imag.is_signed() and imag else "+"
    return f"{_decimal_text(real, plain)}{sign}{_decimal_text(imag.copy_abs(), plain)}i"


def _rational_text(fields: Json, plain: bool) -> str:
    assert isinstance(fields, dict)
    return f"{fields['numerator']}/{fields['denominator']}"


_SPELT: dict[str, Callable[[Json, bool], str]] = {
    **dict.fromkeys(("int64", "uint64", "integer"), lambda fields, _: _digits(_whole(fields))),
    "binary64": lambda fields, plain: _float_text(_float64(fields), False, plain),
    "binary32": lambda fields, plain: _float_text(_float32(fields), True, plain),
    "decimal": lambda fields, plain: _decimal_text(_decimal_value(fields), plain),
    "complex": _complex_text,
    "rational": _rational_text,
}


def _spelling(kind: str) -> Callable[[Case, Json], str | None]:
    """The text a write of the value would write, as this adapter spells it, which a refused
    write's refusal must not hold and a caller's refusal is handed."""
    spelt = _SPELT.get(kind)

    def spell(case: Case, fields: Json) -> str | None:
        return None if spelt is None else spelt(fields, _plain(case))

    return spell


# ── the formats ──────────────────────────────────────────────────────────────────────────────


def _bound(text: str) -> Decimal:
    """A bound as the library takes it: the exact ``Decimal`` the text writes."""
    return _exact(text)


def _size_figures(setting: Json, side: str, caller: bool) -> dict[str, Any]:
    """A size refusal carries the bits as its bound and the signedness beside it, as The size of
    an integer says, the library's and the caller's alike."""
    return {"bound": setting["bits"], "signed": setting["signed"]}


def _bound_figures(setting: Json, side: str, caller: bool) -> dict[str, Any]:
    """A bound on the value is handed to the caller's refusal as the library was given it, the
    exact ``Decimal`` of the case's text; the library's own refusal carries none."""
    return {"bound": _bound(setting)} if caller else {}


_OPTION_FIGURES = {"size": _size_figures, **dict.fromkeys(_BOUNDS, _bound_figures)}
# A float format hands the caller's refusal a bound rounded to its width, and a step by no bound.
_FLOATS = frozenset({"binary64", "hex-float"})
_FLOATS32 = frozenset({"binary32", "hex-float32"})


def _nearest32(exact: Decimal) -> float:
    """The binary32 nearest an exact value, ties to the even one, rounded once and never through a
    binary64 (A float's bound), as the ``float`` of the same value. A bound past the greatest
    makes no format, so no such value is asked here."""
    if not exact:
        return math.copysign(0.0, -1.0 if exact.is_signed() else 1.0)
    held = abs(Fraction(exact))
    power = held.numerator.bit_length() - held.denominator.bit_length()
    if Fraction(2) ** power > held:
        power -= 1
    quantum = max(power, -126) - 23
    steps = round(held / Fraction(2) ** quantum)
    return math.copysign(float(steps * Fraction(2) ** quantum), -1.0 if exact < 0 else 1.0)


def _float_bound_figures(width: Callable[[Decimal], float]) -> Callable[..., dict[str, Any]]:
    def figures(setting: Json, side: str, caller: bool) -> dict[str, Any]:
        """A float format hands the caller's refusal a bound as the nearest float of its width to
        the case's text; the library's own refusal carries none."""
        return {"bound": width(_bound(setting))} if caller else {}

    return figures


def _float_figures(width: Callable[[Decimal], float]) -> dict[str, Any]:
    return {
        **dict.fromkeys(
            ("min", "exclusive_min", "max", "exclusive_max"), _float_bound_figures(width)
        ),
        "multiple_of": lambda setting, side, caller: {},
    }


_FLOAT_FIGURES = _float_figures(float)
_FLOAT32_FIGURES = _float_figures(_nearest32)


def _maker(
    factory: Callable[..., Any], fixed: Mapping[str, Any] | None = None, refusals: bool = True
) -> Callable[[Options | None, Any], Any]:
    def make(options: Options | None, callers: Any) -> Any:
        given: dict[str, Any] = dict(fixed or {})
        for name, setting in (options or {}).items():
            if name in _BOUNDS:
                given[name] = _bound(setting)
            elif name == "size":
                given[name] = IntegerSize(bits=setting["bits"], signed=setting["signed"])
            else:
                given[name] = setting
        if callers is not None and refusals:
            given |= {"read_refusal": callers.read, "write_refusal": callers.write}
        return factory(**given)

    return make


_HANDED: dict[str, Callable[[Mapping[str, Any]], PortRefusal]] = {
    "syntax": lambda h: PortRefusal("syntax", h["reason"], index=h["index"]),
    "length": lambda h: PortRefusal(
        "constraint", h["constraint"], count=h["count"], bound=h["bound"]
    ),
    "size": lambda h: PortRefusal(
        "constraint", "SIZE", bound=h["size"].bits, figures={"signed": h["size"].signed}
    ),
    "bound": lambda h: PortRefusal("constraint", h["constraint"], bound=h["bound"]),
    "constraint": lambda h: PortRefusal("constraint", h["constraint"]),
    "limit": lambda h: PortRefusal("limit", h["limit"], index=h.get("index"), bound=h["bound"]),
    "unwritable": lambda h: PortRefusal("unwritable", h["reason"]),
}


def _handed(side: str, method: str, handed: Mapping[str, Any]) -> PortRefusal:
    """What the library handed the reader's caller refusal, as the reader holds a refusal."""
    if method not in _HANDED:
        raise AssertionError(f"no refusal of the library is handed to {method}")
    return _HANDED[method](handed)


_OPTIONS = {
    **dict.fromkeys(_SWITCHES, "an option, held through the format the case's options make"),
    **dict.fromkeys((*_DIGITS, "min_length", "max_length"), "an option, as allow_plus_sign"),
}
_TYPED_OPTIONS = {**_OPTIONS, **dict.fromkeys((*_BOUNDS, "size"), "an option, as allow_plus_sign")}
_BINARY64_STANDARD = {
    "STANDARD": "the format of no option, of binary64's width, asked under binary64 and hex-float",
}
_FORMAT_MEMBERS = {
    "STANDARD": "asked as the format of no option, beside the one made of none",
    "DEFAULT_READ_REFUSAL": "the refusal a format made of no refusal raises, which is asked",
    "DEFAULT_WRITE_REFUSAL": "the same, of a write",
    "ReadRefusal": "the protocol of the reader's caller refusal of a read",
    "WriteRefusal": "the protocol of the reader's caller refusal of a write",
}


def _typed(
    kind: str,
    factory: Any,
    reads: list[Read],
    fields: Callable[[Any], Json],
    unasked: Mapping[str, str],
    *,
    width: str | None = None,
    writes: tuple[Write, ...] = (),
    write_text: WriteText | None = None,
    value: Callable[[Json], Any] | None = None,
    digit_run: Callable[[str, str, Options | None], int | None] | None = None,
    more: Callable[[Case], list[str]] | None = None,
    more_required: Callable[[Case], list[str]] | None = None,
    more_value: Callable[[Case, Any, Mapping[str, Any]], list[str]] | None = None,
) -> FormatAdapter:
    fixed = {"width": width} if width is not None else None
    return FormatAdapter(
        more=more,
        more_required=more_required,
        more_value=more_value,
        listing=LISTINGS[kind],
        factory=factory.__name__,
        make=_maker(factory, fixed),
        reads=tuple(reads),
        writes=writes,
        write_text=write_text,
        standard=None if width == "binary32" else ("STANDARD", factory.STANDARD),
        reads_octets=False,
        protocols=(factory.ReadRefusal, factory.WriteRefusal),
        handed=_handed,
        options_refusal=(ValueError, TypeError),
        value=value,
        fields=fields,
        spelling=_spelling(kind),
        digit_run=digit_run,
        option_figures=(
            _FLOAT32_FIGURES
            if kind in _FLOATS32
            else _FLOAT_FIGURES
            if kind in _FLOATS
            else _OPTION_FIGURES
        ),
        unasked={
            **_TYPED_OPTIONS,
            **_FORMAT_MEMBERS,
            **(_BINARY64_STANDARD if width == "binary32" else {}),
            **unasked,
        },
    )


def _digit_run(option: str, written: str, options: Options | None) -> int | None:
    """The run of digits a bound holds in a text a typed write writes, a decimal one (The bounds
    on digits): ``max_integer_digits`` the digits before the point of a number with no point and
    no exponent, and of one with either where ``max_decimal_integer_digits`` is unset;
    ``max_decimal_integer_digits`` those of one with either; ``max_fraction_digits`` those after the
    point. None where the bound holds no run of the text."""
    m = _DECIMAL_TEXT.fullmatch(written)
    if m is None:
        return None
    decimal = m[2] is not None or m[3] is not None
    if option == "max_fraction_digits":
        return len(m[2]) if m[2] is not None else None
    if option == "max_decimal_integer_digits":
        return len(m[1]) if decimal else None
    if option == "max_integer_digits":
        if decimal and "max_decimal_integer_digits" in (options or {}):
            return None
        return len(m[1])
    return None


def _held(fields: Json, value: Any) -> tuple[Any, ...] | None:
    return None if value is None else (value,)


_INTEGER_WRITES = (Write("write", _held, "is_writable"),)
_FLOAT_WRITES = (Write("write", _held, "is_writable"),)
_TEXT_WRITE = WriteText("write_str", "is_writable_str")

_OF_INTEGER = "a read of the format integer, asked there"
_INT64_UNASKED = {
    "read": _OF_INTEGER,
    "try_read": _OF_INTEGER,
    "is_valid": "whether a text is an integer, of the format integer; no read of this format"
    " answers whether a text is of it",
    "read_str": _OF_INTEGER,
    "try_read_str": _OF_INTEGER,
    "write_str": "the write of a text of the format integer, which it judges by read",
    "is_writable_str": "the check of the same",
    "allow_integral_decimals": "an option, as allow_plus_sign",
}
_OF_HEX = "a read of a hexadecimal float, of the format hex-float"
_OF_DECIMAL_FLOAT = "a read of a number to a float, of the format binary64"
_FLOAT_UNASKED = {
    "read_hex_float": _OF_HEX,
    "try_read_hex_float": _OF_HEX,
    "is_valid_hex_float": _OF_HEX,
    "refuse_overflow": "an option, as allow_plus_sign",
    "width": "the format's width, which make sets for binary32",
}
_HEX_UNASKED = {
    "read": _OF_DECIMAL_FLOAT,
    "try_read": _OF_DECIMAL_FLOAT,
    "is_valid": _OF_DECIMAL_FLOAT,
    "read_str": _OF_DECIMAL_FLOAT,
    "try_read_str": _OF_DECIMAL_FLOAT,
    "write_str": "a write of a text of the format binary64, which it judges by read",
    "is_writable_str": "the check of the same",
    "refuse_overflow": "an option, as allow_plus_sign",
    "width": "the format's width, which make sets for hex-float32",
}


# ── what no case states, asked through more ─────────────────────────────────────────────────


def _answer(call: Callable[[], Any]) -> tuple[str, Any]:
    """What a call answered, or the library's refusal it raised, by its class and its name."""
    try:
        return ("value", call())
    except (NumberSyntaxError, NumberConstraintError, NumberLimitError) as error:
        name = getattr(error, "reason", None) or getattr(error, "constraint", None)
        return ("refused", (type(error).__name__, name or getattr(error, "limit", None)))


def _key(value: Any) -> Any:
    """A value as the library's types hold it: a ``Decimal`` by its digits and exponent, a float
    by its bits, any NaN as one."""
    if type(value) is Decimal:
        return ("Decimal", value.as_tuple())
    if type(value) is float:
        return ("float", "nan" if math.isnan(value) else struct.pack(">d", value))
    if type(value) is Complex:
        return ("Complex", value.real.as_tuple(), value.imag.as_tuple())
    return (type(value).__name__, value)


def _same(left: tuple[str, Any], right: tuple[str, Any]) -> bool:
    """Whether two answers are one: the same refusal, or the same value."""
    if left[0] != right[0]:
        return False
    if left[0] == "refused":
        return bool(left[1] == right[1])
    return bool(_key(left[1]) == _key(right[1]))


_FORM_TYPES = {
    "integer": "IntegerForm",
    "based-integer": "BasedIntegerForm",
    "float": "FloatForm",
    "special-value": "SpecialValueForm",
}


def _form_values(case: Case) -> list[str]:
    """The exact value of a form and its nearest float (The exact value of a form), which no case
    states: each accepted form read on to its value, against what the format of the same options
    reads of the same text, refusal for refusal. Of a ``number`` its decimal and its float, the
    float read with the special values admitted, so that an overflow is the infinity it rounds to;
    of a ``rational`` its fraction; of a ``complex`` its complex number."""
    if case.input is None or case.refused is not None or not isinstance(case.accepted, dict):
        return []
    options = dict(case.options or {})
    grammar = NumberGrammar(**options)
    text = case.input
    asked: list[tuple[str, tuple[str, Any], tuple[str, Any]]] = []
    if case.format == "rational":
        form: Any = recorded(grammar.parse_rational, text)
        read: Callable[..., Any] = RationalFormat(**options).read
        asked.append(
            (
                "to_fraction",
                _answer(lambda: recorded(form.to_fraction)),
                _answer(lambda: recorded(read, text)),
            )
        )
    elif case.format == "complex":
        form = recorded(grammar.parse_complex, text)
        read = ComplexFormat(**options).read
        asked.append(
            (
                "to_complex",
                _answer(lambda: recorded(form.to_complex)),
                _answer(lambda: recorded(read, text)),
            )
        )
    else:
        form = recorded(grammar.parse, text)
        if case.accepted["kind"] != "special-value":
            read = DecimalFormat(**options).read
            asked.append(
                (
                    "to_decimal",
                    _answer(lambda: recorded(form.to_decimal)),
                    _answer(lambda: recorded(read, text)),
                )
            )
        nearest = FloatFormat(**{**options, "allow_special_values": True}).read
        asked.append(
            (
                "to_float",
                _answer(lambda: recorded(form.to_float)),
                _answer(lambda: recorded(nearest, text)),
            )
        )
    return [
        f"{type(form).__name__}.{name} answered {got!r}, and the format reads {want!r}"
        for name, got, want in asked
        if not _same(got, want)
    ]


def _form_values_asked(case: Case) -> list[str]:
    if case.input is None or case.refused is not None or not isinstance(case.accepted, dict):
        return []
    if case.format == "rational":
        return ["NumberGrammar.parse_rational", "RationalForm.to_fraction", "RationalFormat.read"]
    if case.format == "complex":
        return ["NumberGrammar.parse_complex", "ComplexForm.to_complex", "ComplexFormat.read"]
    form = _FORM_TYPES[case.accepted["kind"]]
    asked = ["NumberGrammar.parse", f"{form}.to_float", "FloatFormat.read"]
    if form != "SpecialValueForm":
        asked += [f"{form}.to_decimal", "DecimalFormat.read"]
    return asked


_SPECIALS = FloatFormat(allow_special_values=True)


def _stated_binary64(case: Case) -> Json:
    """The binary64 a case of a text states it reads; None where it states none. The reader asks
    no ``more`` of a ``value`` case, so the values of ``binary64`` and ``binary64-text`` are not
    asked here."""
    if case.input is not None and isinstance(case.accepted, str):
        return case.accepted
    return None


def _spelt_float(case: Case) -> list[str]:
    """``format_float`` of each binary64 a case reads, read back to the same float with the
    special values admitted (Writing): a finite float's spelling is the port's own, and no case
    states it."""
    bits = _stated_binary64(case)
    if bits is None:
        return []
    value = _float64(bits)
    text = recorded(format_float, value)
    back = recorded(_SPECIALS.try_read, text)
    if back is None or not _same(("value", back), ("value", value)):
        return [f"format_float wrote {text!a}, which reads back as {back!r}"]
    return []


def _spelt_float_asked(case: Case) -> list[str]:
    stated = _stated_binary64(case) is not None or case.value is not ABSENT
    return ["format_float", "FloatFormat.try_read"] if stated else []


def _spelt_value(case: Case, value: Any, answered: Mapping[str, Any]) -> list[str]:
    """``format_float`` of a binary64 a case of a value states, read back to the same float with
    the special values admitted (Writing)."""
    text = recorded(format_float, value)
    back = recorded(_SPECIALS.try_read, text)
    if back is None or not _same(("value", back), ("value", value)):
        return [f"format_float wrote {text!a}, which reads back as {back!r}"]
    return []


def _negative_zero(case: Case, value: Any, answered: Mapping[str, Any]) -> list[str]:
    """A negative zero is written as the zero of no sign (Writing, ``decimal-text``): of a case's
    zero, the writer of its options writes ``-0`` with its exponent as it writes the zero. A zero
    is found by ``is_zero``, which the decimal in Python answers without turning a vast
    coefficient into an ``int``, as a comparison with 0 does."""
    if not value.is_zero() or case.refused is not None:
        return []
    writer = _maker(DecimalWriter, refusals=False)(case.options, None)
    negative = value.copy_negate()
    text = recorded(writer.write, negative)
    if text != case.written:
        return [f"DecimalWriter.write wrote {text!a} of {negative!r}, expected {case.written!a}"]
    return []


def _negative_zero_asked(case: Case) -> list[str]:
    zero = isinstance(case.value, dict) and case.value.get("unscaled") in (0, "0")
    return ["DecimalWriter.write"] if zero and case.refused is None else []


_SPELT_FLOATS: dict[str, Any] = {
    "more": _spelt_float,
    "more_value": _spelt_value,
    "more_required": _spelt_float_asked,
}


def _integer(kind: str) -> FormatAdapter:
    if kind == "integer":
        reads = [*_reads(("read", "try_read", "is_valid"), _integer_fields), *_STR_READS]
        unasked = {
            "read_int64": "a read of the format int64, asked there",
            "try_read_int64": "the same",
            "read_uint64": "a read of the format uint64, asked there",
            "try_read_uint64": "the same",
            "allow_integral_decimals": "an option, as allow_plus_sign",
        }
        write_text: WriteText | None = _TEXT_WRITE
    else:
        own = "int64" if kind == "int64" else "uint64"
        other = "uint64" if kind == "int64" else "int64"
        reads = _reads((f"read_{own}", f"try_read_{own}", None), _integer_fields)
        unasked = {
            **_INT64_UNASKED,
            f"read_{other}": f"a read of the format {other}, asked there",
            f"try_read_{other}": "the same",
        }
        write_text = None
    return _typed(
        kind,
        IntegerFormat,
        reads,
        _integer_fields,
        unasked,
        writes=_INTEGER_WRITES,
        write_text=write_text,
        value=_whole,
        digit_run=_digit_run,
    )


def _float(kind: str) -> FormatAdapter:
    binary32 = kind in ("binary32", "hex-float32")
    fields = _bits32 if binary32 else _bits64
    width = "binary32" if binary32 else None
    if kind in ("hex-float", "hex-float32"):
        reads = _reads(("read_hex_float", "try_read_hex_float", "is_valid_hex_float"), fields)
        return _typed(
            kind,
            FloatFormat,
            reads,
            fields,
            _HEX_UNASKED,
            width=width,
            writes=_FLOAT_WRITES,
            value=_float32 if binary32 else _float64,
            digit_run=_digit_run,
            **({} if binary32 else _SPELT_FLOATS),
        )
    reads = [*_reads(("read", "try_read", "is_valid"), fields), *_STR_READS]
    return _typed(
        kind,
        FloatFormat,
        reads,
        fields,
        _FLOAT_UNASKED,
        width=width,
        writes=_FLOAT_WRITES,
        write_text=_TEXT_WRITE,
        value=_float32 if binary32 else _float64,
        digit_run=_digit_run,
        **({} if binary32 else _SPELT_FLOATS),
    )


def _decimal() -> FormatAdapter:
    reads = [*_reads(("read", "try_read", "is_valid"), _decimal_fields), *_STR_READS]
    return _typed(
        "decimal",
        DecimalFormat,
        reads,
        _decimal_fields,
        {},
        writes=(Write("write", _held, "is_writable"),),
        write_text=_TEXT_WRITE,
        value=_decimal_value,
        digit_run=_digit_run,
    )


def _rational_held(fields: Json, value: Any) -> tuple[Any, ...] | None:
    """A ``Fraction`` holds its terms reduced: one whose terms are not the case's is no
    question of ``write``, which writes the terms the host holds."""
    assert isinstance(fields, dict)
    if value is None or _digits(value.denominator) != fields["denominator"]:
        return None
    return (value,)


def _rational_terms_of(fields: Json, value: Any) -> tuple[Any, ...] | None:
    assert isinstance(fields, dict)
    return _whole(fields["numerator"]), _whole(fields["denominator"])


def _rational_form(form: Any) -> Json:
    if type(form) is not RationalForm:
        raise AssertionError(f"a {type(form).__name__}, and no rational form")
    return _present(sign=form.sign, numerator=form.numerator, denominator=form.denominator)


def _complex_form(form: Any) -> Json:
    if type(form) is not ComplexForm:
        raise AssertionError(f"a {type(form).__name__}, and no complex form")
    return _present(
        real_sign=form.real_sign,
        real=form.real,
        imaginary_sign=form.imag_sign,
        imaginary=form.imag,
    )


_FORM_READS = {
    "rational": ("parse_rational", "try_parse_rational", _rational_form),
    "complex": ("parse_complex", "try_parse_complex", _complex_form),
}


def _grammar_of(case: Case) -> NumberGrammar | None:
    """The grammar of a case's options, which reads the form; None of a case of options refused,
    which asks it nothing."""
    if case.refused == {"options": True}:
        return None
    return NumberGrammar(**(case.options or {}))


def _form_reads(kind: str) -> list[Read]:
    """The read of a text to its form as written, which the grammar gives and the format reads on
    to a value, asked of the grammar of the case's options with every hold of a read."""
    raising, quiet, form_of = _FORM_READS[kind]
    reader = ("NumberGrammar", _grammar_of)
    return [
        Read(raising, "raising", answer=lambda v, c: form_of(v), reader=reader),
        Read(quiet, "quiet", answer=lambda v, c: form_of(v), reader=reader),
    ]


def _fraction_of(fields: Json) -> Fraction:
    if not isinstance(fields, dict):
        raise AssertionError("a rational's fields that are no object")
    return Fraction(_whole(fields["numerator"]), _whole(fields["denominator"]))


def _rational() -> FormatAdapter:
    reads = [
        Read("read", "raising", answer=lambda v, c: _rational_fields(v), expected=_rational_value),
        Read(
            "try_read", "quiet", answer=lambda v, c: _rational_fields(v), expected=_rational_value
        ),
        Read("is_valid", "whether"),
        Read(
            "read_value",
            "raising",
            _value_function,
            answer=_through_calls(_terms_fields),
            handed=Handed(2),
            expected=_rational_as_written,
        ),
        Read(
            "try_read_value",
            "quiet",
            _value_function,
            answer=_through_calls(_terms_fields),
            handed=Handed(2),
            expected=_rational_as_written,
        ),
        *_STR_READS,
        *_form_reads("rational"),
    ]
    return FormatAdapter(
        listing=LISTINGS["rational"],
        factory="RationalFormat",
        make=_maker(RationalFormat),
        reads=tuple(reads),
        writes=(
            Write("write", _rational_held, "is_writable"),
            Write("write_value", _rational_terms_of, "is_writable_value"),
        ),
        write_text=_TEXT_WRITE,
        standard=("STANDARD", RationalFormat.STANDARD),
        reads_octets=False,
        protocols=(RationalFormat.ReadRefusal, RationalFormat.WriteRefusal),
        handed=_handed,
        value=_fraction_of,
        fields=_rational_fields,
        accepted_value=lambda form: Fraction(*_rational_terms(form)),
        more=_form_values,
        more_required=_form_values_asked,
        spelling=_spelling("rational"),
        unasked={**_OPTIONS, **_FORMAT_MEMBERS},
    )


def _complex_of(fields: Json) -> Complex:
    assert isinstance(fields, dict)
    return Complex(_decimal_of(fields["real"]), _decimal_of(fields["imaginary"]))


def _complex() -> FormatAdapter:
    reads = [
        Read("read", "raising", answer=lambda v, c: _complex_fields(v), expected=_complex_value),
        Read("try_read", "quiet", answer=lambda v, c: _complex_fields(v), expected=_complex_value),
        Read("is_valid", "whether"),
        Read(
            "read_value",
            "raising",
            _value_function,
            answer=_through_calls(_parts_fields),
            handed=Handed(2),
            expected=_complex_value,
        ),
        Read(
            "try_read_value",
            "quiet",
            _value_function,
            answer=_through_calls(_parts_fields),
            handed=Handed(2),
            expected=_complex_value,
        ),
        *_STR_READS,
        *_form_reads("complex"),
    ]

    def parts(fields: Json, value: Any) -> tuple[Any, ...] | None:
        return None if value is None else (value.real, value.imag)

    return FormatAdapter(
        listing=LISTINGS["complex"],
        factory="ComplexFormat",
        make=_maker(ComplexFormat),
        reads=tuple(reads),
        writes=(
            Write("write", _held, "is_writable"),
            Write("write_value", parts, "is_writable_value"),
        ),
        write_text=_TEXT_WRITE,
        standard=("STANDARD", ComplexFormat.STANDARD),
        reads_octets=False,
        protocols=(ComplexFormat.ReadRefusal, ComplexFormat.WriteRefusal),
        handed=_handed,
        value=_complex_of,
        fields=_complex_fields,
        accepted_value=lambda form: Complex(*_complex_parts(form)),
        more=_form_values,
        more_required=_form_values_asked,
        spelling=_spelling("complex"),
        unasked={**_OPTIONS, **_FORMAT_MEMBERS},
    )


_GRAMMAR_MEMBERS = {
    **_OPTIONS,
    "parse_rational": "the rational form, a read of the format rational, asked there",
    "try_parse_rational": "the same",
    "parse_complex": "the complex form, a read of the format complex, asked there",
    "try_parse_complex": "the same",
}


def _grammar(kind: str) -> FormatAdapter:
    if kind == "number":
        reads = _reads(("parse", "try_parse", "is_valid"), _number_form)
        unasked = {**_GRAMMAR_MEMBERS, "scan": "of the format scan", "try_scan": "the same"}
        fields: Callable[[Any], Json] = _number_form
    else:
        reads = [
            Read("scan", "raising", answer=lambda v, c: _scan_fields(v), indexes=("end",)),
            Read("try_scan", "quiet", answer=lambda v, c: _scan_fields(v), indexes=("end",)),
        ]
        unasked = {
            **_GRAMMAR_MEMBERS,
            "parse": "of the format number",
            "try_parse": "the same",
            "is_valid": "the same",
        }
        fields = _scan_fields
    return FormatAdapter(
        listing=LISTINGS[kind],
        factory="NumberGrammar",
        make=_maker(NumberGrammar, refusals=False),
        reads=tuple(reads),
        reads_octets=False,
        protocols=None,
        fields=fields,
        more=_form_values if kind == "number" else None,
        more_required=_form_values_asked if kind == "number" else None,
        unasked=unasked,
    )


class _FloatText:
    """``format_float`` as the write of a format, which the reader asks by its name."""

    write = staticmethod(format_float)


def _binary64_text() -> FormatAdapter:
    return FormatAdapter(
        listing=LISTINGS["binary64-text"],
        factory="format_float",
        make=lambda options, callers: _FloatText(),
        reads=(),
        writes=(Write("write", _held),),
        reads_octets=False,
        value=_float64,
        fields=_bits64,
        more_value=_spelt_value,
        more_required=lambda case: ["format_float", "FloatFormat.try_read"],
    )


def _decimal_writer() -> FormatAdapter:
    return FormatAdapter(
        listing=LISTINGS["decimal-text"],
        factory="DecimalWriter",
        make=_maker(DecimalWriter, refusals=False),
        reads=(),
        writes=(Write("write", _held),),
        reads_octets=False,
        value=_decimal_value,
        fields=_decimal_fields,
        more_value=_negative_zero,
        more_required=_negative_zero_asked,
        unasked=dict.fromkeys(
            ("max_fraction_digits", "min_fraction_digits", "rounding", "max_integer_digits"),
            "an option of the writer, held through the writer the case's options make",
        ),
    )


FORMATS: dict[str, FormatAdapter] = {
    "number": _grammar("number"),
    "scan": _grammar("scan"),
    "rational": _rational(),
    "complex": _complex(),
    "hex-float": _float("hex-float"),
    "hex-float32": _float("hex-float32"),
    "binary32": _float("binary32"),
    "int64": _integer("int64"),
    "uint64": _integer("uint64"),
    "integer": _integer("integer"),
    "binary64": _float("binary64"),
    "decimal": _decimal(),
    "binary64-text": _binary64_text(),
    "decimal-text": _decimal_writer(),
}


# The one class of each kind every format's own refusals are.
_CLASSES: dict[RefusalKind, type[BaseException]] = {
    "syntax": NumberSyntaxError,
    "constraint": NumberConstraintError,
    "limit": NumberLimitError,
    "unwritable": NumberTextError,
}


def _the_whole_text(case: Case) -> list[str]:
    """A refusal holds nothing of the input, of any length (Judging a case): the whole text is the
    part named, so a text of one or two characters is held as a longer one is."""
    return [case.input] if isinstance(case.input, str) else []


FORMATS = {
    name: replace(fa, refusal_class=_CLASSES, hidden_parts=_the_whole_text)
    for name, fa in FORMATS.items()
}


def _refusal(thrown: BaseException) -> PortRefusal | None:
    """The library's refusal as the reader holds it."""
    if type(thrown) is NumberSyntaxError:
        return PortRefusal("syntax", thrown.reason, index=thrown.index)
    if type(thrown) is NumberConstraintError:
        figures = {} if thrown.signed is None else {"signed": thrown.signed}
        return PortRefusal(
            "constraint", thrown.constraint, count=thrown.count, bound=thrown.bound, figures=figures
        )
    if type(thrown) is NumberLimitError:
        return PortRefusal("limit", thrown.limit, index=thrown.index, bound=thrown.bound)
    if type(thrown) is NumberTextError:
        return PortRefusal("unwritable", thrown.reason)
    return None


_DECIMAL_TEXT = re.compile(r"[-+]?([0-9_]*)(?:\.([0-9_]*))?(?:[eE]([-+]?[0-9_]+))?")


def _adjusted(case: Case) -> int | None:
    """The exponent of the leading digit of a case's decimal, of its text or its value, worked
    out from its digits, since ``decimal`` builds no value of an exponent past its own bounds."""
    if case.input is not None:
        m = _DECIMAL_TEXT.fullmatch(case.input)
        if m is None:
            return None
        whole, fraction = m[1].replace("_", ""), (m[2] or "").replace("_", "")
        exponent = _whole(m[3].replace("_", "")) if m[3] else 0
        digits = (whole + fraction).lstrip("0")
        if not digits:
            return None
        return (
            exponent
            + len(whole + fraction)
            - len(fraction)
            - 1
            - (len(whole + fraction) - len(digits))
        )
    if isinstance(case.value, dict) and "unscaled" in case.value:
        unscaled = str(case.value["unscaled"]).removeprefix("-")
        return None if unscaled == "0" else _whole(case.value["exponent"]) + len(unscaled) - 1
    return None


def _limit_bounds(kind: str, limit: str, case: Case) -> tuple[int, ...]:
    """The end of decimal128's exponent a decimal passes, by its exponent and not its sign."""
    if limit != "exponent":
        return ()
    adjusted = _adjusted(case)
    if adjusted is None:
        return ()
    return (_EMAX,) if adjusted > _EMAX else (_ETINY,)


def _past_int32(case: Case) -> bool:
    """A ``decimal-text`` value whose exponent is past an ``int32``."""
    value = case.value
    return (
        case.format == "decimal-text"
        and isinstance(value, dict)
        and not -(2**31) <= _whole(value["exponent"]) < 2**31
    )


def _unreduced(case: Case) -> bool:
    """A ``rational`` value whose terms are not in their lowest."""
    value = case.value
    if case.format != "rational" or not isinstance(value, dict):
        return False
    numerator, denominator = _whole(value["numerator"]), _whole(value["denominator"])
    return math.gcd(numerator, denominator) != 1 if numerator else denominator != 1


ADAPTER = Adapter(
    hub="ltr8-number",
    pin=PIN,
    root=ROOT,
    formats=FORMATS,
    counts=Counts(
        run=29852,
        skipped={"octets": 779},
        asked={
            "BasedIntegerForm.to_decimal": 267,
            "BasedIntegerForm.to_float": 267,
            "ComplexForm.to_complex": 492,
            "ComplexFormat": 10,
            "ComplexFormat with the reader's refusals": 10,
            "ComplexFormat.read": 492,
            "DecimalFormat": 71,
            "DecimalFormat with the reader's refusals": 71,
            "DecimalFormat.read": 2_294,
            "DecimalWriter": 10,
            "DecimalWriter.write": 69,
            "FloatForm.to_decimal": 1_226,
            "FloatForm.to_float": 1_226,
            "FloatFormat": 513,
            "FloatFormat with the reader's refusals": 513,
            "FloatFormat.read": 2_421,
            "FloatFormat.try_read": 1_177,
            "IntegerForm.to_decimal": 801,
            "IntegerForm.to_float": 801,
            "IntegerFormat": 172,
            "IntegerFormat with the reader's refusals": 172,
            "NumberGrammar": 40,
            "NumberGrammar.parse": 2_421,
            "NumberGrammar.parse_complex": 492,
            "NumberGrammar.parse_rational": 221,
            "RationalForm.to_fraction": 221,
            "RationalFormat": 10,
            "RationalFormat with the reader's refusals": 10,
            "RationalFormat.read": 221,
            "SpecialValueForm.to_float": 127,
            "by ComplexFormat": 66_017,
            "by ComplexFormat with the reader's refusals": 66_017,
            "by DecimalFormat": 35_661,
            "by DecimalFormat with the reader's refusals": 35_661,
            "by DecimalWriter": 874,
            "by FloatFormat": 108_846,
            "by FloatFormat with the reader's refusals": 108_846,
            "by IntegerFormat": 55_813,
            "by IntegerFormat with the reader's refusals": 55_813,
            "by NumberGrammar": 227_106,
            "by RationalFormat": 47_075,
            "by RationalFormat with the reader's refusals": 47_075,
            "by STANDARD": 37_691,
            "by format_float": 3,
            "format_float": 1_177,
            "is_valid(a range of a str in its own characters)": 25_899,
            "is_valid(a range of a str)": 26_028,
            "is_valid(a range of a str beside lone surrogates)": 26_028,
            "is_valid(str)": 26_028,
            "is_valid(a str whose methods lie)": 26_028,
            "is_valid_hex_float(a range of a str in its own characters)": 5_352,
            "is_valid_hex_float(a range of a str)": 5_360,
            "is_valid_hex_float(a range of a str beside lone surrogates)": 5_360,
            "is_valid_hex_float(str)": 5_360,
            "is_valid_hex_float(a str whose methods lie)": 5_360,
            "is_writable": 8_295,
            "is_writable again": 2_422,
            "is_writable_str": 16_973,
            "is_writable_value": 1_172,
            "parse(a range of a str in its own characters)": 8_990,
            "parse(a range of a str)": 9_055,
            "parse(a range of a str beside lone surrogates)": 9_055,
            "parse(str)": 9_055,
            "parse(a str whose methods lie)": 9_055,
            "parse_complex(a range of a str in its own characters)": 1_719,
            "parse_complex(a range of a str)": 1_730,
            "parse_complex(a range of a str beside lone surrogates)": 1_730,
            "parse_complex(str)": 1_730,
            "parse_complex(a str whose methods lie)": 1_730,
            "parse_rational(a range of a str in its own characters)": 1_269,
            "parse_rational(a range of a str)": 1_271,
            "parse_rational(a range of a str beside lone surrogates)": 1_271,
            "parse_rational(str)": 1_271,
            "parse_rational(a str whose methods lie)": 1_271,
            "read again": 1_467,
            "read again, nothing read": 256,
            "read back": 3_260,
            "read(a range of a str in its own characters)": 16_909,
            "read(a range of a str)": 16_973,
            "read(a range of a str beside lone surrogates)": 16_973,
            "read(str)": 16_973,
            "read(a str whose methods lie)": 16_973,
            "read_hex_float(a range of a str in its own characters)": 5_352,
            "read_hex_float(a range of a str)": 5_360,
            "read_hex_float(a range of a str beside lone surrogates)": 5_360,
            "read_hex_float(str)": 5_360,
            "read_hex_float(a str whose methods lie)": 5_360,
            "read_int64(a range of a str in its own characters)": 3_001,
            "read_int64(a range of a str)": 3_012,
            "read_int64(a range of a str beside lone surrogates)": 3_012,
            "read_int64(str)": 3_012,
            "read_int64(a str whose methods lie)": 3_012,
            "read_str(a range of a str in its own characters)": 16_909,
            "read_str(a range of a str)": 16_973,
            "read_str(a range of a str beside lone surrogates)": 16_973,
            "read_str(str)": 16_973,
            "read_str(a str whose methods lie)": 16_973,
            "read_uint64(a range of a str in its own characters)": 753,
            "read_uint64(a range of a str)": 760,
            "read_uint64(a range of a str beside lone surrogates)": 760,
            "read_uint64(str)": 760,
            "read_uint64(a str whose methods lie)": 760,
            "read_value(a range of a str in its own characters)": 6_451,
            "read_value(a range of a str)": 6_478,
            "read_value(a range of a str beside lone surrogates)": 6_478,
            "read_value(str)": 6_478,
            "read_value(a str whose methods lie)": 6_478,
            "scan(a range of a str in its own characters)": 6_118,
            "scan(a range of a str)": 6_157,
            "scan(a range of a str beside lone surrogates)": 6_157,
            "scan(str)": 6_157,
            "scan(a str whose methods lie)": 6_157,
            "try_parse(a range of a str in its own characters)": 8_990,
            "try_parse(a range of a str)": 9_055,
            "try_parse(a range of a str beside lone surrogates)": 9_055,
            "try_parse(str)": 9_055,
            "try_parse(a str whose methods lie)": 9_055,
            "try_parse_complex(a range of a str in its own characters)": 1_719,
            "try_parse_complex(a range of a str)": 1_730,
            "try_parse_complex(a range of a str beside lone surrogates)": 1_730,
            "try_parse_complex(str)": 1_730,
            "try_parse_complex(a str whose methods lie)": 1_730,
            "try_parse_rational(a range of a str in its own characters)": 1_269,
            "try_parse_rational(a range of a str)": 1_271,
            "try_parse_rational(a range of a str beside lone surrogates)": 1_271,
            "try_parse_rational(str)": 1_271,
            "try_parse_rational(a str whose methods lie)": 1_271,
            "try_read(a range of a str in its own characters)": 16_909,
            "try_read(a range of a str)": 16_973,
            "try_read(a range of a str beside lone surrogates)": 16_973,
            "try_read(str)": 16_973,
            "try_read(a str whose methods lie)": 16_973,
            "try_read_hex_float(a range of a str in its own characters)": 5_352,
            "try_read_hex_float(a range of a str)": 5_360,
            "try_read_hex_float(a range of a str beside lone surrogates)": 5_360,
            "try_read_hex_float(str)": 5_360,
            "try_read_hex_float(a str whose methods lie)": 5_360,
            "try_read_int64(a range of a str in its own characters)": 3_001,
            "try_read_int64(a range of a str)": 3_012,
            "try_read_int64(a range of a str beside lone surrogates)": 3_012,
            "try_read_int64(str)": 3_012,
            "try_read_int64(a str whose methods lie)": 3_012,
            "try_read_str(a range of a str in its own characters)": 16_909,
            "try_read_str(a range of a str)": 16_973,
            "try_read_str(a range of a str beside lone surrogates)": 16_973,
            "try_read_str(str)": 16_973,
            "try_read_str(a str whose methods lie)": 16_973,
            "try_read_uint64(a range of a str in its own characters)": 753,
            "try_read_uint64(a range of a str)": 760,
            "try_read_uint64(a range of a str beside lone surrogates)": 760,
            "try_read_uint64(str)": 760,
            "try_read_uint64(a str whose methods lie)": 760,
            "try_read_value(a range of a str in its own characters)": 6_451,
            "try_read_value(a range of a str)": 6_478,
            "try_read_value(a range of a str beside lone surrogates)": 6_478,
            "try_read_value(str)": 6_478,
            "try_read_value(a str whose methods lie)": 6_478,
            "try_scan(a range of a str in its own characters)": 6_118,
            "try_scan(a range of a str)": 6_157,
            "try_scan(a range of a str beside lone surrogates)": 6_157,
            "try_scan(str)": 6_157,
            "try_scan(a str whose methods lie)": 6_157,
            "write": 9_172,
            "write again": 2_422,
            "write_str": 16_973,
            "write_value": 1_172,
            "written past the ceiling": 4,
        },
    ),
    package=package,
    set_aside={
        "NumberForm": "the type of the forms parse gives",
        "Complex": "a value the reader makes of a case's fields and holds a read to",
        "IntegerSize": "an option's value, which make builds of a case's size",
        "Constraint": "a type of the names a constraint refusal holds",
        "Limit": "a type of the names a limit refusal holds",
        "Reason": "a type of the names a syntax refusal holds",
        "TextReason": "a type of the names an unwritable refusal holds",
        "Radix": "a type of a based integer's radix",
        "Rounding": "a type of the names the writer's rounding holds",
        "Sign": "a type of a form's sign",
        "Width": "a type of the names a float format's width holds",
        "NumberParserError": "the base of the refusals of a read",
    },
    refusal_classes={
        "syntax": (NumberSyntaxError,),
        "constraint": (NumberConstraintError,),
        "limit": (NumberLimitError,),
        "unwritable": (NumberTextError,),
    },
    refusal=_refusal,
    refusal_fields={
        "reason": "name",
        "constraint": "name",
        "limit": "name",
        "index": "figure",
        "count": "figure",
        "bound": "bound",
        "signed": "bound",
    },
    declared={"octets": "every read takes a str, and none takes bytes (docs/differences.md)"},
    own={
        "allow_leading_zeros": lambda case: "allow_leading_zeros" in (case.options or {}),
        "refuse_exponent": lambda case: "refuse_exponent" in (case.options or {}),
        "digit_bounds": lambda case: (
            case.format != "decimal-text"
            and any(bound in (case.options or {}) for bound in _DIGITS)
        ),
        "decimal_writer": lambda case: case.format == "decimal-text",
        "exponent_past_int32": _past_int32,
        "size": lambda case: "size" in (case.options or {}),
        "uint64": lambda case: case.format == "uint64",
        "special_values_switch": lambda case: (
            case.format in ("rational", "complex", "hex-float", "hex-float32")
            and "allow_special_values" in (case.options or {})
        ),
        "rational_terms": _unreduced,
    },
    limit_bounds=_limit_bounds,
    untabled={
        **{f"option {name}": "The options" for name in _SWITCHES},
        "option allow_integral_decimals": "The options",
        "option refuse_overflow": "The options",
        "option size": "The options",
        "constraint size": "The options",
        "reason END": "The formats",
        "reason NAN": "The formats",
        "reason INFINITY": "The formats",
    },
    sections={
        "The formats": {
            "NumberGrammar.parse": 2_421,
            "IntegerForm.to_decimal": 801,
            "IntegerForm.to_float": 801,
            "BasedIntegerForm.to_decimal": 267,
            "BasedIntegerForm.to_float": 267,
            "FloatForm.to_decimal": 1_226,
            "FloatForm.to_float": 1_226,
            "SpecialValueForm.to_float": 127,
            "DecimalFormat.read": 2_294,
            "FloatFormat.read": 2_421,
            "NumberGrammar.parse_rational": 221,
            "RationalForm.to_fraction": 221,
            "RationalFormat.read": 221,
            "NumberGrammar.parse_complex": 492,
            "ComplexForm.to_complex": 492,
            "ComplexFormat.read": 492,
        },
        "The options": "its rules, asked through each case that sets an option, the figures of a"
        " refusal for a size and for a bound on the value among them; a length that is no integer,"
        " which no case can state, is held by test_options.py::test_a_length_is_an_int",
        "Writing": {
            "format_float": 1_177,
            "FloatFormat.try_read": 1_177,
            "DecimalWriter.write": 69,
        },
        "Allowed differences": "no difference of the hub's docs/differences.md that changes an"
        " answer is the Python's, so each case is held as stated",
        "The choices": "the choices within families, asked through their cases",
        "Disputed cases": "no case is disputed, and the reader reads none",
        "The tools": "the hub's tools, of which the shared tests run the plants",
    },
)
