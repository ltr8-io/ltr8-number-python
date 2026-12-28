"""
The project's conformance suite, the hub's ``conformance/cases/`` at the commit ``SUITE_PIN`` names,
which ``scripts/fetch-suite.sh`` brings into ``.suite/``.

There is a test for each file of the suite, which fails with every case of it that failed, and tests
of the suite as a whole. A suite that is not fetched, or is of another commit, fails them all.
``LTR8_HUB_NUMBER`` names a checkout of the hub to read in place of ``.suite/``, so that a change of
the suite is tried before the pin moves.
"""

from __future__ import annotations

import decimal
import math
import os
import re
import struct
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from functools import cache, partial
from pathlib import Path
from typing import Any, TypeAlias

import pytest

from ltr8.number import (
    BasedIntegerForm,
    ComplexForm,
    DecimalFormat,
    FloatForm,
    FloatFormat,
    IntegerForm,
    IntegerFormat,
    NumberConstraintError,
    NumberForm,
    NumberGrammar,
    NumberLimitError,
    NumberSyntaxError,
    RationalForm,
    SpecialValueForm,
    Width,
    format_float,
)
from tests.changed import CHANGED
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Family,
    Format,
    NoParser,
    Refused,
    Shape,
    Written,
    read_suite,
)

ROOT = Path(__file__).resolve().parent.parent

# The cases of each format at the commit pinned, so that a moved pin shows what it brings.
COUNTS = {
    "binary32": 749,
    "binary64": 866,
    "binary64-text": 3,
    "complex": 395,
    "decimal": 890,
    "hex-float": 707,
    "hex-float32": 679,
    "int64": 734,
    "integer": 776,
    "number": 1_671,
    "rational": 240,
    "scan": 292,
}
TOTAL = 8_002
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {"octets": 779, "lone_surrogates": 7}
# The port reads a ``str``, and a ``bytes`` is a ``TypeError``, so it lacks the one capability.
# ``docs/differences.md`` of the hub states it.
DECLARED = frozenset({"octets"})

SIGNALS = [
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
BOUNDS = ("min", "exclusive_min", "max", "exclusive_max", "multiple_of")


# What the hub's README says of each format.


def _matching(pattern: str) -> Shape:
    expression = re.compile(pattern)
    return lambda value: isinstance(value, str) and expression.fullmatch(value) is not None


def _is_bool(value: Any) -> bool:
    return isinstance(value, bool)


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_object(*required: str, optional: tuple[str, ...] = ()) -> Shape:
    """An object of those keys, whose values are strings and integers."""
    return lambda value: (
        isinstance(value, dict)
        and set(required) <= value.keys() <= {*required, *optional}
        and all(isinstance(item, str) or _is_int(item) for item in value.values())
    )


_NUMBER_FORMS = {
    "integer": _is_object("kind", "digits", "value", optional=("sign",)),
    "based-integer": _is_object("kind", "radix", "digits", "value", optional=("sign",)),
    "float": _is_object(
        "kind",
        "unscaled",
        "scale",
        optional=("sign", "integer", "fraction", "exponent", "exponent_sign"),
    ),
    "special-value": _is_object("kind", "special", optional=("sign",)),
}


def _is_number_form(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and value.get("kind") in _NUMBER_FORMS
        and _NUMBER_FORMS[value["kind"]](value)
    )


_INTEGER = _matching(r"-?(?:0|[1-9][0-9]*)")
_BITS64 = _matching(r"[0-9a-f]{16}")
_BITS32 = _matching(r"[0-9a-f]{8}")
_BOUND = _matching(r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?")

_GRAMMAR: dict[str, Shape] = {
    "allow_plus_sign": _is_bool,
    "allow_leading_point": _is_bool,
    "allow_separators": _is_bool,
    "allow_radix_prefixes": _is_bool,
    "allow_special_values": _is_bool,
    "min_length": _is_int,
    "max_length": _is_int,
}
_LENGTHS = frozenset({"min_length", "max_length"})
_MALFORMED = {"CHARACTER": True, "END": True}


def _formed(value: Shape) -> Format:
    return Format(value, _GRAMMAR, _MALFORMED, _LENGTHS, defaults=frozenset({"max_length"}))


def _typed(
    value: Shape, *reasons: str, switch: str | None = None, rules: tuple[str, ...] = ()
) -> Format:
    # An option that refuses is a constraint of its own name, as ``refuse_overflow`` is.
    constraints = frozenset({"refuse_overflow"}) if switch == "refuse_overflow" else frozenset()
    options = {**_GRAMMAR, **dict.fromkeys(BOUNDS, _BOUND)}
    if switch is not None:
        options[switch] = _is_bool
    return Format(
        value,
        options,
        {**_MALFORMED, **dict.fromkeys(reasons, True)},
        _LENGTHS | set(BOUNDS) | set(rules) | constraints,
        # A rule is no option, and holds whatever a case sets.
        defaults=frozenset({"max_length", *rules}),
    )


FORMATS = {
    "number": _formed(_is_number_form),
    "scan": Format(_is_object("end"), _GRAMMAR, _MALFORMED),
    "rational": _formed(_is_object("numerator", "denominator", optional=("sign",))),
    "complex": _formed(
        _is_object("imaginary", optional=("real_sign", "real", "imaginary_sign")),
    ),
    "int64": _typed(
        _INTEGER, "DECIMAL", "SPECIAL_VALUE", "RANGE", switch="allow_integral_decimals"
    ),
    "integer": _typed(_INTEGER, "DECIMAL", "SPECIAL_VALUE", switch="allow_integral_decimals"),
    "decimal": _typed(_is_object("unscaled", "exponent"), "SPECIAL_VALUE", rules=("exponent",)),
    "binary64": _typed(_BITS64, switch="refuse_overflow"),
    "binary32": _typed(_BITS32, switch="refuse_overflow"),
    "hex-float": _typed(_BITS64, switch="refuse_overflow"),
    "hex-float32": _typed(_BITS32, switch="refuse_overflow"),
    "binary64-text": Format(_BITS64, reads=False, writes=True),
}


# What the library answers, as the suite states it.


@contextmanager
def _any_digits() -> Iterator[None]:
    """Lets this reader write and read an ``int`` of any size, under whatever limit it is run."""
    digits = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(0)
    try:
        yield
    finally:
        sys.set_int_max_str_digits(digits)


def _written_out(value: int) -> str:
    with _any_digits():
        return str(value)


def _present(**parts: str | int | None) -> dict[str, str | int]:
    return {name: part for name, part in parts.items() if part is not None}


def _number_form(form: NumberForm) -> Any:
    match form:
        case IntegerForm():
            return _present(
                kind="integer", sign=form.sign, digits=form.digits, value=_written_out(form.value)
            )
        case BasedIntegerForm():
            return _present(
                kind="based-integer",
                sign=form.sign,
                radix=form.radix,
                digits=form.digits,
                value=_written_out(form.value),
            )
        case FloatForm():
            return _present(
                kind="float",
                sign=form.sign,
                integer=form.integer,
                fraction=form.fraction,
                exponent=form.exponent,
                exponent_sign=form.exponent_sign,
                unscaled=_written_out(form.unscaled),
                scale=form.scale,
            )
        case SpecialValueForm():
            return _present(kind="special-value", sign=form.sign, special=form.special)


def _rational_form(form: RationalForm) -> Any:
    return _present(sign=form.sign, numerator=form.numerator, denominator=form.denominator)


def _complex_form(form: ComplexForm) -> Any:
    return _present(
        real_sign=form.real_sign, real=form.real, imaginary_sign=form.imag_sign, imaginary=form.imag
    )


def _integer(value: int) -> Any:
    assert type(value) is int
    return _written_out(value)


def _decimal(value: Decimal) -> Any:
    sign, digits, exponent = value.as_tuple()
    unscaled = "".join(map(str, digits))
    # A zero of a sign would show here as "-0", which the suite never states.
    return {"unscaled": f"{'-' if sign else ''}{unscaled}", "exponent": str(exponent)}


def _binary64(value: float) -> Any:
    return struct.pack(">d", value).hex()


def _binary32(value: float) -> Any:
    packed = struct.pack(">f", value)
    (held,) = struct.unpack(">f", packed)
    assert held == value or math.isnan(value), f"{value!r} is no binary32"
    return packed.hex()


Read: TypeAlias = Callable[[str, int, int], Any]
"""A read of a text, from an index to an index."""


def _reads(case: Case) -> Iterator[tuple[str, Read, Read, Callable[[Any], Any]]]:
    """
    Each read the library has for the case's format, made with its options: its name, the read that
    raises, the one that answers None, and what makes its answer the suite's.
    """
    in_grammar = {name: value for name, value in case.options.items() if name in _GRAMMAR}
    grammar = NumberGrammar(**in_grammar)
    match case.format:
        case "number":
            yield "parse", grammar.parse, grammar.try_parse, _number_form
        case "rational":
            yield (
                "parse_rational",
                grammar.parse_rational,
                grammar.try_parse_rational,
                _rational_form,
            )
        case "complex":
            yield "parse_complex", grammar.parse_complex, grammar.try_parse_complex, _complex_form
        case "scan":
            yield "scan", grammar.scan, grammar.try_scan, lambda end: {"end": end}
        case _:
            for parser in _parsers(case, grammar):
                yield from _typed_reads(case.format, parser)


def _typed_reads(
    name: str, fmt: IntegerFormat | DecimalFormat | FloatFormat
) -> Iterator[tuple[str, Read, Read, Callable[[Any], Any]]]:
    match name, fmt:
        case "int64", IntegerFormat():
            yield "read_int64", fmt.read_int64, fmt.try_read_int64, _integer
        case "integer", IntegerFormat():
            yield "read", fmt.read, fmt.try_read, _integer
        case "decimal", DecimalFormat():
            yield "read", fmt.read, fmt.try_read, _decimal
        case "binary64", FloatFormat():
            yield "read", fmt.read, fmt.try_read, _binary64
        case "binary32", FloatFormat():
            yield "read", fmt.read, fmt.try_read, _binary32
        case "hex-float", FloatFormat():
            yield "read_hex_float", fmt.read_hex_float, fmt.try_read_hex_float, _binary64
        case "hex-float32", FloatFormat():
            yield "read_hex_float", fmt.read_hex_float, fmt.try_read_hex_float, _binary32
        case _:
            raise AssertionError(f"no read is asked of {name}")


def _parsers(
    case: Case, grammar: NumberGrammar
) -> Iterator[IntegerFormat | DecimalFormat | FloatFormat]:
    """The case's format, its bounds each a ``Decimal``, and again with those an ``int`` can be."""
    options = {name: value for name, value in case.options.items() if name not in _GRAMMAR}
    texts = {name: text for name, text in options.items() if name in BOUNDS}
    with _any_digits():
        decimals = {name: Decimal(text) for name, text in texts.items()}
        whole = {name: int(t) for name, t in texts.items() if re.fullmatch("-?[0-9]+", t)}
    settings = [options | decimals]
    if whole and case.format in ("int64", "integer", "decimal"):
        settings.append(options | decimals | whole)
    for setting in settings:
        yield _made(case.format, grammar, setting)


def _made(
    name: str, grammar: NumberGrammar, options: dict[str, Any]
) -> IntegerFormat | DecimalFormat | FloatFormat:
    given = {option: getattr(grammar, option) for option in _GRAMMAR} | options
    if name in ("int64", "integer"):
        return IntegerFormat(**given)
    if name == "decimal":
        return DecimalFormat(**given)
    width: Width = "binary32" if name in ("binary32", "hex-float32") else "binary64"
    return FloatFormat(width=width, **given)


# A case is asked of its text alone, and of its text in a larger one that goes on as a number does
# on either side, and whose length in UTF-8 is not its length.
_BEFORE = "\N{GREEK SMALL LETTER PI} = 1"
_AFTER = "0_\N{GRINNING FACE}"


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    if isinstance(case.outcome, Written):
        (value,) = struct.unpack(">d", bytes.fromhex(case.value))
        text = format_float(value)
        return [] if text == case.outcome.text else [f"format_float: {text!a}"]
    if isinstance(case.outcome, NoParser):
        try:
            made = [name for name, *_ in _reads(case)]
        except ValueError:
            return []
        return [f"{name}: the options make a parser" for name in made]
    if case.text is None:
        raise AssertionError(f"{case.id} has no text")
    text = case.text
    try:
        reads = list(_reads(case))
    except ValueError as error:
        return [f"the options make no format: {error}"]
    failures: list[str] = []
    for name, read, attempt, stated in reads:
        expected = _expected(case, 0)
        answer = _answer(read, stated, text, 0, len(text))
        if answer != expected:
            failures.append(f"{name}: {answer}, and not {expected}")
        larger, start = _BEFORE + text + _AFTER, len(_BEFORE)
        expected = _expected(case, start)
        answer = _answer(read, stated, larger, start, start + len(text))
        if answer != expected:
            failures.append(f"{name} in a larger text: {answer}, and not {expected}")
        tried = _answer(attempt, partial(_or_none, stated), text, 0, len(text))
        wanted = _expected(case, 0) if isinstance(case.outcome, Accepted) else ("read", None)
        if tried != wanted:
            failures.append(f"try_{name}: {tried}, and not {wanted}")
    if case.format == "number":
        valid = NumberGrammar(**case.options).is_valid(text)
        if valid is not isinstance(case.outcome, Accepted):
            failures.append(f"is_valid: {valid}")
    return failures


def _or_none(stated: Callable[[Any], Any], answer: Any) -> Any:
    return None if answer is None else stated(answer)


@cache
def _limits() -> frozenset[str]:
    """
    The refusals that the hub's README lists under ``## The limits``, by the port's names, which are
    in upper case: the first cell of each row of its table, between backquotes. A case refused for
    one passes only if the refusal is a ``NumberLimitError`` of that limit, with the case's index
    where it has one; any other, if it is of the kind its case states.
    """
    other = os.environ.get("LTR8_HUB_NUMBER")
    cases = (
        Path(other) / "conformance" / "cases" if other is not None else ROOT / ".suite" / "cases"
    )
    lines = (cases / "README.md").read_text(encoding="utf-8").splitlines()
    start = lines.index("## The limits")
    names: set[str] = set()
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        found = re.match(r"\| `([A-Za-z_]+)` \| ", line)
        if found:
            names.add(found.group(1).upper())
    assert names, "the README lists no limit"
    return frozenset(names)


def _expected(case: Case, start: int) -> tuple[object, ...]:
    match case.outcome:
        case Refused(reason, index):
            assert index is not None
            kind = "limit" if reason in _limits() else "refused"
            return (kind, reason, index + start)
        case Broken(constraint):
            # The suite names the option as the port takes it, and the port names it as a reason is.
            if constraint.upper() in _limits():
                return ("limit", constraint.upper(), None)
            return ("broken", constraint.upper())
        case Accepted(value):
            if case.format == "scan":
                return ("read", {"end": value["end"] + start})
            return ("read", value)
    raise AssertionError(f"{case.id} states no answer to a read")


def _answer(
    read: Read, stated: Callable[[Any], Any], text: str, pos: int, endpos: int
) -> tuple[object, ...]:
    try:
        return ("read", stated(read(text, pos, endpos)))
    except NumberSyntaxError as error:
        return ("refused", error.reason, error.index)
    except NumberLimitError as error:
        return ("limit", error.limit, error.index)
    except NumberConstraintError as error:
        return ("broken", error.constraint)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))


# The suite, read once.


@cache
def _suite() -> dict[str, Family]:
    other = os.environ.get("LTR8_HUB_NUMBER")
    if other is not None:
        return read_suite(Path(other) / "conformance" / "cases", FORMATS)
    fetched = ROOT / ".suite" / "PIN"
    pin = (ROOT / "SUITE_PIN").read_text(encoding="ascii")
    if not fetched.is_file() or fetched.read_text(encoding="ascii") != pin:
        missing = "the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
        return {"": Family(faults=[missing])}
    return read_suite(ROOT / ".suite" / "cases", FORMATS)


def _is_run(case: Case) -> bool:
    return not case.capabilities & DECLARED


@pytest.mark.parametrize("file", _suite(), ids=lambda file: file or "suite")
def test_answers_every_case(file: str) -> None:
    family = _suite()[file]
    failures = [f"fault: {fault}" for fault in family.faults]
    for case in family.cases:
        if _is_run(case):
            found = judge(case)
            if case.id in CHANGED and not found:
                failures.append(f"{case.id}: answered as the pin states, and is listed as changed")
            elif case.id not in CHANGED:
                failures += [f"{case.id}: {failure}" for failure in found]
    if failures:
        pytest.fail(f"{file}\n" + "\n".join(failures), pytrace=False)


def test_lists_cases_of_the_suite() -> None:
    ids = {case.id for family in _suite().values() for case in family.cases if _is_run(case)}
    assert CHANGED.keys() <= ids
    assert Counter(CHANGED.values()) == {
        _because("rounded to the width"): 148,
        _because("infinity makes"): 218,
        _because("NaN under"): 18,
        _because("special value"): 40,
        _because("REFUSE_OVERFLOW"): 148,
        _because("real alone"): 3,
        _because(".inf"): 1,
    }
    assert len(CHANGED) == 576


def _because(part: str) -> str:
    (rule,) = {rule for rule in CHANGED.values() if part in rule}
    return rule


def test_answers_alike_whatever_surrounds_it() -> None:
    # Every signal of ``decimal`` raises, and its context holds one digit and no exponent.
    context = decimal.Context(
        prec=1, rounding=decimal.ROUND_UP, Emin=0, Emax=0, capitals=0, clamp=1, traps=SIGNALS
    )
    digits = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(sys.int_info.str_digits_check_threshold)
    try:
        with decimal.localcontext(context):
            passed = [
                not judge(case)
                for family in _suite().values()
                for case in family.cases
                if _is_run(case) and case.id not in CHANGED
            ]
    finally:
        sys.set_int_max_str_digits(digits)
    assert passed == [True] * (TOTAL - CAPABILITIES["octets"] - len(CHANGED))


def test_asks_every_case_there_is() -> None:
    cases = [case for family in _suite().values() for case in family.cases]
    assert Counter(case.format for case in cases) == COUNTS
    assert len(cases) == TOTAL
    marked = Counter(mark for case in cases for mark in case.capabilities)
    assert marked == CAPABILITIES
    # The cases skipped are exactly those that the declaration marks.
    skipped = [case for case in cases if not _is_run(case)]
    assert len(skipped) == CAPABILITIES["octets"]
    assert all(case.octets is not None for case in skipped)
    assert len(cases) - len(skipped) == 7_223


def test_finds_a_wrong_answer() -> None:
    """Each kind of statement, made wrong in a case of each format, fails that case."""
    asked = set()
    for family in _suite().values():
        for case in family.cases:
            kind = (case.format, type(case.outcome))
            if kind not in asked and _is_run(case) and case.id not in CHANGED:
                asked.add(kind)
                assert judge(case) == []
                assert judge(_made_wrong(case))
    assert len(asked) == 4 * 10 + 3 + 1


def test_holds_a_changed_case_to_fail() -> None:
    """A case listed as changed that the formats answered as the pin states would fail the run."""
    (case,) = (
        case
        for family in _suite().values()
        for case in family.cases
        if case.id == "rfc-8259.number.49"
    )
    assert case.id in CHANGED
    assert judge(case)
    assert not judge(replace(case, outcome=Refused("INFINITY", 0)))


def _made_wrong(case: Case) -> Case:
    match case.outcome:
        case Refused(reason, index):
            assert index is not None
            return replace(case, outcome=Refused(reason, index + 1))
        case Broken(constraint):
            other = "min_length" if constraint == "max_length" else "max_length"
            return replace(case, outcome=Broken(other))
        case NoParser():
            return replace(case, options={})
        case Accepted(value):
            wrong = {"end": value["end"] + 1} if case.format == "scan" else "no answer"
            return replace(case, outcome=Accepted(wrong, None))
        case Written(text):
            return replace(case, outcome=Written(text + "0"))
