# ltr8-number — a number's text, RFC 8259 and wider forms

A Python library, `ltr8.number`. It depends on nothing. Every module but `__init__.py` is private:

| File | What it holds |
|---|---|
| `_patterns.py` | The grammar of each format, as two regular expressions: one of a whole text, and one of the longest prefix that a text of the format may begin with |
| `_grammar.py` | `NumberGrammar`: its options, the length of a text, the bounds on digits, the refusal of its form, and the reads to a form |
| `_forms.py` | The forms and their values, `Complex`, and the one way to an exact `Decimal` |
| `_base.py` | What the formats share: the grammar's options, the two refusals, the quiet reads and the write rule |
| `_integer_format.py`, `_decimal_format.py`, `_float_format.py`, `_rational_format.py`, `_complex_format.py` | Each format: its own options, its reads and its writes |
| `_values.py`, `_spell.py` | A matched number's value, and the spelling of each value a format writes |
| `_bounds.py` | The bounds, the step and an integer's size |
| `_exact.py` | Arithmetic on an exact value, in integers alone, and its rounding to a float |
| `_fault.py`, `_errors.py` | Why a text or a value is refused, as plain data, and the library's refusals |
| `_writer.py`, `_format.py` | `DecimalWriter`, and `format_float` |
| `_kind.py`, `_held.py` | A type told by the object's own type, and what a `Fraction` and a `Decimal` hold, read by their slots |

**The port judges a text by its own grammar, and by no parser of Python's.** `int`, `float` and
`Decimal` each admit what the grammar does not: space around a number, the digits of every script,
`1.` and `inf`. They are called only on a text already judged, to make its value. `re` is the engine
of the grammar, with every digit written as `[0-9]`.

`README.md` is the account a consumer reads. Outstanding work is the hub's issues, and this
repository keeps no list of its own.

This repository is the Python port of the ltr8-number project, one library in several languages,
managed from its hub, `../ltr8-number`
([ltr8-io/ltr8-number](https://github.com/ltr8-io/ltr8-number)), whose `CLAUDE.md` describes the
flow across repositories. The hub holds what every port shares:

- the issues, for every port: this repository takes none;
- `conformance/cases/`, the conformance suite, whose `README.md` is the contract of what every port
  answers. The tests here read it at the hub commit `SUITE_PIN` names;
- `docs/surface.md`, each public name in each language;
- `docs/differences.md`, the differences between ports that are deliberate. This port has none that
  changes an answer, and lacks the capability `octets`, since it reads a `str`;
- `docs/releasing.md`, the rules every release keeps.

Three of the project's rules bear on every change here:

- **No port is the reference.** The standards are, and the hub's contract. What another port answers
  settles nothing.
- **A change starts from an issue at the hub**, which a commit and a pull request name as
  `Refs ltr8-io/ltr8-number#N` and never close. Issues are off in this repository, and third parties
  cannot open pull requests here (`CONTRIBUTING.md`).
- **The ports agree on `MAJOR.MINOR`, and the patch is this port's own.** A minor or major
  version is released in every port together, on the owner's word, and this port with nothing to
  change still releases the number. A patch is this port's alone: a fix to a defect against the
  suite, to the cost or to the build, or packaging Python alone needs. It changes no surface and
  no answer the suite asks for, and moves no other port's number. A prerelease is this port's own
  and claims no alignment.

## Build

**This list is the CI job, in order** (`.github/workflows/ci.yml`).

```bash
python -m pip install --upgrade pip  # a dependency group needs pip 25.1 or later
python -m pip install --group dev
ruff check
ruff format --check
mypy                                 # --strict, over src and tests
scripts/fetch-suite.sh               # the conformance suite, into .suite/, at SUITE_PIN
pytest
python tests/pure_decimal.py         # the tests again, with decimal in Python
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment, imports it
```

CI runs the job on Python 3.11.0, the oldest `pyproject.toml` admits, on `ubuntu-24.04`, since
`actions/setup-python` has no 3.11 before 3.11.15 for `ubuntu-26.04`, and on the newest released
line, 3.15, on `ubuntu-26.04`. The job is named `Python 3.11`, as `main`'s protection asks. CPython
3.11.0 to 3.11.4 has a fault in `re` that a pattern may meet.

- The tests run against `src/`, with nothing installed. `scripts/smoke.sh` takes the one wheel in
  `dist/`, so `dist/` holds only what the build just left there.
- `scripts/fetch-suite.sh` takes the suite from the sibling checkout `../ltr8-number` where that
  holds the commit, and otherwise from GitHub, with no token. A suite that is not fetched, or is of
  another commit, fails the tests and is never skipped.
- `LTR8_HUB_NUMBER` names another directory of the hub's suite to read the cases of. A git checkout
  of the hub is held by its own commit: its `HEAD` must be `SUITE_PIN`, nothing under its
  `conformance/` may differ from that commit, each file compared with the commit's blob so that no
  index flag or ignore hides a change, and a `PIN` in it is not read. Any other directory is held by
  its `PIN`, as `.suite/` is. To try a change to the suite before the pin moves, commit it in a
  clone of the hub, set `SUITE_PIN` to that commit in the working tree alone, uncommitted, and name
  the clone. With it, the hub's `ltr8cases.py plant` shows that the reader finds a fault: give
  `--out` a directory `conformance/cases` within one that holds a `PIN` of the pin, and name that
  directory.

## Shipping a change

Every change reaches `main` through a pull request, prose included.

1. The change serves an issue at the hub, unless it is of prose alone. It is made on a branch from
   an up-to-date `main`.
2. A fix starts from its test, seen to fail without it.
3. The whole of Build passes on Python 3.11 and on 3.15, each in an environment of its own.
4. `README.md` and the Invariants below are true of the branch, and `CHANGELOG.md` has what a user
   sees, under `## Unreleased`.
5. Each commit and the pull request name the issue as `Refs ltr8-io/ltr8-number#N`, never with a
   closing keyword.
6. A CI result is believed only once its run is matched to the head commit by its SHA
   (`gh run list --commit <sha>`).
7. A pull request of code is read by someone who did not write it. The manager merges it, with a
   merge commit, and deletes its branch.

## Releasing

A version published on PyPI is permanent, and no version is set anywhere until the owner has
agreed it. `pyproject.toml` holds the next development version, `1.0.1.dev0`, and no
`Private :: Do Not Upload` classifier.

1. Before the first tag, the owner makes the environment `pypi` in this repository, with themselves
   as required reviewer and the tags `v*` alone admitted, and a pending trusted publisher on PyPI:
   owner `ltr8-io`, repository `ltr8-number-python`, workflow `release.yml`, environment `pypi`.
   Without the environment the workflow would wait for nobody.
2. A pull request sets `version`, in PEP 440's spelling, gives the changelog's section its version
   and day. On the owner's word its merge commit is tagged `v<version>`.
3. The tag runs `.github/workflows/release.yml`. It refuses a tag that is not the version or is not
   on `main`, runs the CI job on Python 3.11, and waits at the environment for the owner, whose
   approval publishes.
4. A pull request sets `version` to the next development version.

## Conventions

- Python 3.11, and no runtime dependency, ltr8-unicode-units among them: a `str`'s length is its
  count of code points, and a refusal quotes nothing, so the library would call nothing of it. The
  dev tools are the `dev` dependency group, each pinned
  exactly.
- `ltr8` is a namespace package, with no `src/ltr8/__init__.py`.
- **A comment says why, never what.** Present tense, current contract. The public surface is the one
  place a docstring says what.
- A behaviour is pinned by a test that asserts results exactly.
- No control character, bidirectional control or lone surrogate in source or tests, nor a digit
  beyond ASCII: an escape.
- An internal contradiction is an explicit `raise AssertionError(...)`, never an `assert` statement
  in `src/`, which `python -O` strips.
- 100 columns, prose and code, tables and URLs excepted. `ruff format` wraps no comment.

## Invariants

Each is easy to break silently; the test that holds it is named.

- **Every case of the suite is asked, and passes**: 30,631 at the pin, of version 3 of the case
  format, of which 779 are skipped, the cases of the capability `octets`, since every read takes a
  `str`, and 29,852 run. The suite's reader is `tests/hub/`, the same bytes in every Python port,
  and `tests/hub_adapter.py` is this port's adapter of it, the one file that names the library. The
  count of each file and each capability is asserted, and the capabilities, the README's tables, its
  own sections and the spellings out of bounds are held to the adapter's listing both ways
  (`test_hub_suite.py::test_the_suite_passes`). Each case is asked of every read of the format of no
  option, of the standard format and of one made with the reader's caller refusals, of the whole
  text and of a range of a larger text, of every write and every check, and each figure of the run
  is the adapter's exactly, and held to a count of the case files
  (`::test_the_figures_are_counted_from_the_cases`). A `scan`'s end is held as an index, from the
  larger text's start in a range. The rational and complex forms, of `NumberGrammar`'s
  `parse_rational` and `parse_complex`, are reads of each case of a text of `rational` and
  `complex`, with every hold of a read. Through the adapter's `more`, each accepted form's
  `to_decimal`, `to_float`, `to_fraction` and `to_complex` is held to what `DecimalFormat`,
  `FloatFormat` with the special values, `RationalFormat` and `ComplexFormat` of the same options
  read of the same text, refusal for refusal, and `format_float` of each binary64 a case reads or
  states is read back to the same bits. Of each zero a `decimal-text` case states, `DecimalWriter`
  writes the negative zero as it writes the zero. A case is never changed to fit the port. A
  refusal's class, the one of its kind every format raises, its reason or constraint, its index
  and its count are compared exactly, of a read and of a write, and so is a limit's figure and a
  length's bound. So are a size's bits and signedness, and the bound a caller's refusal is handed:
  the exact `Decimal` of the case's bound, the nearest binary64 to it by `binary64` and
  `hex-float`, and the nearest binary32, rounded once, by `binary32` and `hex-float32`. Every
  refusal holds nothing of the caller's text, its surroundings in a range, or its octets, and the
  whole text is named as a part it must not hold whatever its length, so a text of one or two
  characters is read again with its digits and letters moved, and its refusal's words must not
  change. The run's notes list first, under `NOT HELD:`, what the adapter claims and no reader can
  hold: the sections of the README stated as asking a port nothing of their own, or as naming the
  tests that hold what no case states; `rational: write: 11 values declined by the adapter`, the 11
  `value` cases of terms not in their lowest, which a `Fraction` cannot hold as given, and which
  `write_value` is asked; of each format, that the whole text is the part named; and of each
  format, the reads whose refusal is another where the text is moved, which hold no words so.
- **A suite that is not fetched, or is of another commit, fails** and never skips
  (`::test_a_checkout_at_another_commit_or_none_is_a_fault` and
  `::test_the_environment_names_a_checkout_held_to_the_pin`). Each plant the hub's tool makes, and
  each table of the README planted, fails the reader alone by the hold it names
  (`::test_each_plant_of_the_hub_fails_by_its_hold`,
  `::test_each_table_of_the_readme_is_held_both_ways`). So does an answer planted in the library:
  each entry point answered wrong, or left out, fails the first case that asks it
  (`::test_each_entry_planted_wrong_fails`, `::test_each_entry_left_out_fails`).
- **The suite's reader passes over nothing it does not know**: `tests/hub/test_reader.py` runs it
  over a made-up library and hub (`tests/hub/made_up.py`), each of whose plants fails by the hold
  that catches it. The reader knows nothing of numbers, so that another port can take it.
- **No test is skipped**: a skip would pass where the suite is not fetched (`tests/conftest.py`,
  `tests/hub/test_reader.py::test_no_test_is_skipped`).
- **A length is a count of code points** (`test_length.py`): at the limit, one under and one over,
  for a character of each width and a lone surrogate, and a range of a larger text.
- **A refusal holds nothing of the text**
  (`test_refusals.py::test_a_refusal_holds_nothing_of_the_text`): not its message, args, notes,
  cause or context, for every way to refuse, with a refusal at a character outside ASCII, each
  character looked for as itself, as an escape and as `U+XXXX`, and no quoted character.
- **What surrounds a read changes no answer**: not a `decimal` context of one digit that traps every
  signal, nor `sys.set_int_max_str_digits` at its least (`test_surroundings.py`, which runs the
  whole suite so, through the shared reader). No arithmetic is done on a `Decimal`: its constructor
  and `as_tuple` take no context, where `+`, `%` and `abs` do.
- **An `int` of many digits is read by `digits_to_int`, written by `int_to_digits`, and made a
  `Decimal` by `int_to_decimal`.** `Decimal` is no way round the limit on digits. A Python may be
  built with no `_decimal`, and its `decimal` is then in Python, and goes by `int(text)` and
  `str(int)` itself (`tests/pure_decimal.py`, which runs every test so).
- **A refusal's index is where the longest prefix that the format admits ends.** The two expressions
  of a format agree on every text of four characters, under every setting of the switches
  (`test_patterns.py`). A change to one is a change to both.
- **A digit is one of ASCII's ten.** `\d` and `str.isdigit` take others, and the suite at the pin
  would not show it (`test_refusals.py`).
- **Nothing in the body of a possessive group may fail at or after a repeat.** CPython 3.11.0 to
  3.11.4 has a fault in `re`: such a group does not go back, so `1__` is refused at the wrong index
  and `1_.5` is read as a number. The group of separators is `(?:_[0-9][0-9]*+)*+`: its body fails
  at the digit that follows `_`, before a repeat. A look-ahead that holds a repeat fails in the same
  way. The form costs what the earlier possessive form did, in time and in memory, where a plain
  group would keep far more. The patterns are held to plain ones, on each Python, under every
  setting of the switches, over texts of every format, those of a base after its prefix among them
  (`test_patterns.py::test_a_pattern_with_a_possessive_repeat_matches_as_one_with_none_does`).
- **`re` holds nothing for each character of a text**, since a run of digits is possessive
  (`test_patterns.py::test_holds_nothing_for_each_character`). A scan has no limit of length, and
  otherwise would hold over 60 bytes for each separator.
- **No read copies the rest of a larger text** (`test_ranges.py::test_copies_nothing_of_the_rest`).
  A slice in place of `pos` makes the scan of a document take the square of its length.
- **`pos` and `endpos` are held to the text as `re` holds them** (`test_ranges.py`).
- **An exponent past the ends in `_exact.py` is held as one at the end**, which changes no
  comparison, no multiple and no float (`test_exact.py`). A bound of another greatest size moves the
  ends.
- **A binary32 is rounded once, from the exact value** (`test_exact.py`). `struct.pack("f", …)` of a
  `float` rounds a second time.
- **Every type hint of a public class and function resolves**
  (`test_surface.py::test_every_type_hint_resolves`). `__init__.py` names each class as of
  `ltr8.number`, the formats' `ReadRefusal` and `WriteRefusal` among them, and what reads the hints
  of a class looks for their names there
  (`test_surface.py::test_every_public_class_names_the_package_and_is_found_by_its_name`). So no
  module of a public hint has `from __future__ import annotations`, which would leave a hint as a
  name.
- **A write is judged by the read of the text it would write**, with the same reason, index,
  constraint and figures, and what it writes reads back to the value
  (`test_formats.py::test_a_write_reads_back_and_refuses_where_the_read_of_its_text_does`). A text
  past the length is counted and not built.
- **A quiet read and a check raise nothing in the library and call no refusal**
  (`test_formats.py::test_a_quiet_read_and_the_check_call_no_refusal_and_make_no_exception`). A
  judgement answers a value or a `Fault`, and only a raising read makes an exception of one.
- **A type is told by `issubclass(type(x), ...)`, through `_kind.is_a`, and never by `isinstance`**,
  which an object's `__class__` can lie to; and a value of a subclass is read by the built-in type's
  own methods and slots, which call nothing of the subclass's: `int.__index__`, `str.__str__`,
  `str.__getitem__`, `float.__float__`, the slots' descriptors of `Complex`, and `_held.py`'s
  `fraction_terms` and `decimal_tuple`. A `Fraction`'s properties, and the `as_tuple` of the
  `decimal` written in Python, look the slots up on the object, which a subclass may answer: the
  slots' own descriptors, `Fraction.__dict__["_numerator"]` and the like, read them instead. The C
  `decimal`'s `Decimal.as_tuple` reads the object itself (`test_pretenders.py`, run by
  `tests/pure_decimal.py` too, and `test_str_subclass.py`).
- **Equal forms answer alike, and a form shows each field that it has** (`test_values.py`). A form
  holds the parts written and no limit of its grammar, so one text is one form whatever grammar
  read it.
- **A form answers as a format of its grammar does.** `exact_decimal` is the one way to a
  `Decimal`, for a read, a form and each part of a complex number. It holds a value that is not
  zero to decimal128's exponents, -6,176 to 6,144, for the power of ten of its leading digit, as the
  limit `EXPONENT`, before it is built, and judges nothing of the digits written out
  (`test_values.py`). So a form is made by a grammar alone, and a type checker refuses the call too.
  `IntegerFormat` alone keeps `max_length` on the digits written out.
- **A `Decimal` that is zero has no sign, no exponent above 0 and none below -6,176**
  (`test_values.py`).
- **No attribute of a refusal holds the text.** Its traceback does, as any exception's, until a
  caller drops that (`test_refusals.py::test_holds_the_text_by_its_traceback_alone`). A refusal
  pickles and copies whole, with what a caller added (`test_refusals.py`). An exception that does
  not pickle breaks the pool of the process that raises it.
- **A `float`, a `bool` or a `Fraction` is no bound, and a switch is a `bool`** (`test_options.py`).
- **The wheel holds nothing outside `ltr8/number/`** (`scripts/smoke.sh`). An `ltr8/__init__.py`
  would hide `ltr8.iregex`.
- **The public surface is exactly what `test_surface.py` lists.**
- **The README's examples answer as they are written** (`test_readme.py`).

## Its design in Python

These are this port's own choices, in Python's idiom.

- The value is the host's: `int`, `float`, `decimal.Decimal`, `fractions.Fraction`. `Complex` is our
  own, since Python's `complex` is of two floats. A `Fraction` holds its terms reduced, so a
  rational's `read_value` hands the terms as written and `write_value` writes those it is given;
  `write` of a `Fraction` writes its own.
- A binary32 is a `float`, of the format's `width`, since Python has no type of one. A `float` no
  binary32 holds is refused by `unwritable`, `WIDTH`.
- `read_int64` and `read_uint64` are kept beside `size`: the suite asks `int64` and `uint64` of the
  limit `RANGE`, which a size, a constraint, does not give.
- A text is a `str`, and an index and `pos` count code points. Bytes are a `TypeError`.
- The reasons are the suite's strings, and a constraint is its option's name in upper case, as in
  ltr8-iregex's Python port.
- The text of a read is passed by its place alone, so its name is no promise. `pos` and `endpos` are
  passed by place or by name. The value of `format_float` goes by its place too.
- `try_` answers None, for every read, and only for a refusal: a wrong type still raises. A quiet
  read builds no refusal and raises nothing within.
- `DecimalWriter`'s longest text, 2\*\*29 - 24 code points, is the fixed limit the hub states, the
  same on every host; past it is a plain `ValueError`, built from the value's figures alone.
- `is_valid` is of a `number` alone. For another form, `try_` answers it.
- A form is not told apart by a field, since `match` and `isinstance` do it, and a type checker
  follows them.
- `SpecialValueForm` has no `to_decimal`, so a type checker has the caller settle it first. No form
  reads a decimal on to an `int`: `int(form.to_decimal())` would drop a fraction, which the caller
  has to mean.

## Provenance

The formats were written from the hub's `docs/surface.md`, `docs/differences.md` and
`conformance/cases/README.md`, and judged by the hub's suite at its `main`. The Java and the
TypeScript ports' formats, on their `main`, were read for the methods each format has, `read_value`
of a rational and a complex number alone, and for the list of cases changed since the pin.
