# ltr8-number — a number's text, RFC 8259 and wider forms

A Python library, `ltr8.number`. It depends on nothing. Every module but `__init__.py` is private:

| File | What it holds |
|---|---|
| `_patterns.py` | The grammar of each format, as two regular expressions: one of a whole text, and one of the longest prefix that a text of the format may begin with |
| `_grammar.py` | `NumberGrammar`: its options, the length of a text, the refusal of its form, and the reads to a form |
| `_forms.py` | The forms and their values, `Complex`, and the one way to an exact `Decimal` |
| `_parser.py` | `NumberParser`: its options, and the reads to a value |
| `_bounds.py` | The bounds and the step |
| `_exact.py` | Arithmetic on an exact value, in integers alone, and its rounding to a float |
| `_errors.py`, `_format.py` | The refusals, and a float's text |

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
- `LTR8_HUB_NUMBER` names another checkout of the hub to read the cases of, so that a change to the
  suite is tried before the pin moves. With it, the hub's `ltr8cases.py plant` shows that the reader
  finds a fault: give `--out` a directory `conformance/cases` within the one it names.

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

None has been made. A version published on PyPI is permanent, and no version is set anywhere until
the owner has agreed it. `version` in `pyproject.toml` is a placeholder, `0.0.0.dev0`, and the
classifier `Private :: Do Not Upload` has PyPI refuse the package.

1. Before the first tag, the owner makes the environment `pypi` in this repository, with themselves
   as required reviewer and the tags `v*` alone admitted, and a pending trusted publisher on PyPI:
   owner `ltr8-io`, repository `ltr8-number-python`, workflow `release.yml`, environment `pypi`.
   Without the environment the workflow would wait for nobody.
2. A pull request sets `version`, in PEP 440's spelling, gives the changelog's section its version
   and day, and, the first time, removes the classifier and gives the README its install line. On
   the owner's word its merge commit is tagged `v<version>`.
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

- **Every case of the suite is asked, and passes**: 7,905 at the pin, of which 779 are skipped, the
  cases of the capability `octets`, and 7,126 run, with the count of each format asserted
  (`test_conformance_suite.py`). Each is asked of the read that raises, of the one
  that answers None, and of a range of a larger text. A bound is given as a `Decimal`, and again as
  an `int` where it is one. A case is never changed to fit the port.
- **A length is a count of code points** (`test_length.py`): at the limit, one under and one over,
  for a character of each width and a lone surrogate, and a range of a larger text.
- **A refusal holds nothing of the text**
  (`test_refusals.py::test_a_refusal_holds_nothing_of_the_text`): not its message, args, notes,
  cause or context, for every way to refuse, with a refusal at a character outside ASCII, each
  character looked for as itself, as an escape and as `U+XXXX`, and no quoted character.
- **The suite's reader passes over nothing it does not know** (`test_suite_reader.py`).
  `suite_reader.py` knows nothing of numbers, so that another port can take it.
- **What surrounds a read changes no answer**: not a `decimal` context of one digit that traps every
  signal, nor `sys.set_int_max_str_digits` at its least
  (`test_conformance_suite.py::test_answers_alike_whatever_surrounds_it`, which runs the whole suite
  so). No arithmetic is done on a `Decimal`: its constructor and `as_tuple` take no context, where
  `+`, `%` and `abs` do.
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
  `ltr8.number`, and what reads the hints of a class looks for their names there. So `_errors.py`,
  `_forms.py`, `_grammar.py` and `_parser.py` have no `from __future__ import annotations`, which
  would leave a hint as a name.
- **Equal forms answer alike, and a form shows each field that it has** (`test_values.py`). A form
  holds the parts written and no limit of its grammar, so one text is one form whatever grammar
  read it.
- **A form answers as the parser of its grammar does.** `exact_decimal` is the one way to a
  `Decimal`, for a read, a form and each part of a complex number. It holds a value that is not
  zero to decimal128's exponents, -6,176 to 6,144, for the power of ten of its leading digit, as the
  constraint `EXPONENT`, before it is built, and judges nothing of the digits written out
  (`test_values.py`). So a form is made by a grammar alone, and a type checker refuses the call too.
  `parse_int` alone keeps `max_length` on the digits written out.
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
  own, since Python's `complex` is of two floats.
- A text is a `str`, and an index and `pos` count code points. Bytes are a `TypeError`.
- The reasons are the suite's strings, and a constraint is its option's name in upper case, as in
  ltr8-iregex's Python port.
- The text of a read is passed by its place alone, so its name is no promise. `pos` and `endpos` are
  passed by place or by name. The value of `format_float` goes by its place too.
- `try_` answers None, for every read, and only for a refusal: a wrong type still raises.
- `is_valid` is of a `number` alone. For another form, `try_` answers it.
- A form is not told apart by a field, since `match` and `isinstance` do it, and a type checker
  follows them.
- `SpecialValueForm` has no `to_decimal`, so a type checker has the caller settle it first. No form
  reads a decimal on to an `int`: `int(form.to_decimal())` would drop a fraction, which the caller
  has to mean.
