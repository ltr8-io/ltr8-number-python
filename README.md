# ltr8-number

`ltr8-number` reads a number's text in full, against a grammar the caller sets, and gives its form
as written and its exact value. With no option the grammar is exactly the `number` of
[RFC 8259](https://www.rfc-editor.org/rfc/rfc8259), JSON's. Its switches admit more: a plus sign, a
leading point, digit separators, integers in hexadecimal, octal and binary, and the special values
`.nan` and `.inf` of YAML 1.2.2's core schema. It also reads a rational, a complex number and C99's
hexadecimal float.

Python's own `int`, `float` and `Decimal` each read a text too, and each by a grammar of its own.
All three take space around a number, and the digits of every script. This library takes what its
grammar says and nothing else. It says why and where it refuses a text, and it judges a bound by the
exact number and not by the `float` nearest it.

It is the Python port of the ltr8-number project, whose hub is
[ltr8-io/ltr8-number](https://github.com/ltr8-io/ltr8-number). Every port reads and refuses alike,
by the project's conformance suite.

## Requirements

- Python 3.11 or later.
- No dependencies: the library imports nothing outside the standard library. A length in code
  points is a `str`'s own length, so it takes no help from ltr8-unicode-units.
- Typed: the package carries `py.typed`, and its own types pass `mypy --strict`.

The package is `ltr8-number` and the module is `ltr8.number`:

```
pip install ltr8-number
```

## A first look

```python
from ltr8.number import NumberGrammar, NumberParser

parser = NumberParser(min=0)
parser.parse_int64("1200")  # 1200
parser.parse_float("0.1")  # 0.1
parser.parse_decimal("1.50")  # Decimal('1.50')

grammar = NumberGrammar(allow_separators=True, allow_radix_prefixes=True)
NumberParser(grammar).parse_int("1_000_000")  # 1000000
NumberParser(grammar).parse_int("0xff")  # 255
```

A text that is refused raises a `ValueError` that says why and where:

```python
from ltr8.number import NumberConstraintError, NumberLimitError, NumberSyntaxError

try:
    parser.parse_float("1.x")
except NumberSyntaxError as error:
    error.reason  # 'CHARACTER'
    error.index  # 2
    str(error)  # 'no number goes on at index 2'

try:
    parser.parse_float("-1")
except NumberConstraintError as error:
    error.constraint  # 'MIN'

try:
    parser.parse_int64("9223372036854775808")
except NumberLimitError as error:
    error.limit  # 'RANGE'
    error.bound  # 9223372036854775807
    error.index  # 0
```

Beside each read is one whose name begins `try_`, for a caller who wants no exception:

```python
parser.try_parse_float("1.5")  # 1.5
parser.try_parse_float("1.x")  # None
grammar.is_valid("1.x")  # False
```

## The public surface

`NumberGrammar` says what texts are numbers, and reads one to its form.

| Task                                       | Name                                                              |
| ------------------------------------------ | ----------------------------------------------------------------- |
| Make a grammar                             | `NumberGrammar(allow_plus_sign=…, allow_leading_point=…, allow_separators=…, allow_radix_prefixes=…, allow_special_values=…, min_length=…, max_length=…)` |
| Read a number to its form                  | `parse`, `try_parse`                                              |
| Whether a text is a number                 | `is_valid`                                                        |
| Read a rational, `-6/4`                    | `parse_rational`, `try_parse_rational`                            |
| Read a complex number, `3-4.5i`            | `parse_complex`, `try_parse_complex`                              |
| Where a number in a larger text ends       | `scan`, `try_scan`                                                |

`NumberParser` reads a number to a value of Python's own, and judges it.

| Task                                       | Name                                                              |
| ------------------------------------------ | ----------------------------------------------------------------- |
| Make a parser                              | `NumberParser(grammar, allow_integral_decimals=…, refuse_overflow=…, min=…, exclusive_min=…, max=…, exclusive_max=…, multiple_of=…)` |
| An `int` of 64 bits, signed                | `parse_int64`, `try_parse_int64`                                  |
| An `int` of any size                       | `parse_int`, `try_parse_int`                                      |
| An exact `decimal.Decimal`                 | `parse_decimal`, `try_parse_decimal`                              |
| The nearest `float`, a binary64            | `parse_float`, `try_parse_float`                                  |
| The nearest binary32, as a `float`         | `parse_float32`, `try_parse_float32`                              |
| A hexadecimal float, `0x1.8p3`, to either  | `parse_hex_float`, `parse_hex_float32`, and `try_` of each        |

The rest:

| Task                                       | Name                                                              |
| ------------------------------------------ | ----------------------------------------------------------------- |
| The form of a number                       | `NumberForm`: `IntegerForm`, `BasedIntegerForm`, `FloatForm` or `SpecialValueForm` |
| The form of a rational, of a complex       | `RationalForm`, `ComplexForm`                                     |
| The value that a form is                   | `value`, `to_decimal()`, `to_float()`, `to_fraction()`, `to_complex()` |
| An exact complex number                    | `Complex`, of two `Decimal`s                                      |
| A refusal                                  | `NumberSyntaxError`: `reason`, `index`; `NumberConstraintError`: `constraint`, `bound`; `NumberLimitError`: `limit`, `bound`, `index`; each a `NumberParserError` |
| The types of those names, to annotate with | `Reason`, `Constraint`, `Limit`; and of a form's parts, `Sign`, `Radix`    |
| Write a `float` as text that reads back    | `format_float(value)`                                             |

Every option is passed by keyword. A grammar and a parser are immutable, hashable and equal to
another of the same options, and they pickle. Make one, keep it, and share it between threads.

## A grammar

| Option                 | Admits                                                              |
| ---------------------- | ------------------------------------------------------------------- |
| `allow_plus_sign`      | `+1`                                                                |
| `allow_leading_point`  | `.5`                                                                |
| `allow_separators`     | `1_000`, a `_` between two digits                                   |
| `allow_radix_prefixes` | `0xff`, `0o17`, `0b11`, the prefix in lower case                    |
| `allow_special_values` | `.nan`, and `.inf` and `.infinity` with a sign or none              |

Each is off unless it is `True`. `1.` and `01` are refused under every grammar, and so is any space.

## The length of a text

| What is read                                         | Greatest length by default | Upper bound |
| ---------------------------------------------------- | -------------------------: | ----------: |
| A number, a rational, a complex, a hexadecimal float |                        128 |       1,024 |

The limit is this library's, and no standard's. It protects a program that takes texts from
elsewhere and sets no limit of its own. It counts code points, so that every port refuses the same
texts whatever the width of a character: a `str` is a sequence of them, and a lone surrogate is
one. A text that is not ASCII is not a number, so the count rarely settles more than a refusal for
the length. A caller who needs longer ones says so in the grammar:

```python
long = NumberGrammar(max_length=1_024)
NumberParser(long).parse_int("9" * 1_000) == 10**1_000 - 1  # True
```

- **The length is judged first**, before any character is read. A text past it is refused as a
  `NumberConstraintError` whose constraint is `MAX_LENGTH`, and one that is malformed as a
  `NumberSyntaxError`. `min_length` sets the least length in the same way. The message states the
  limit, in code points:

  ```python
  try:
      NumberParser().parse_int("9" * 129)
  except NumberConstraintError as error:
      error.constraint  # 'MAX_LENGTH'
      str(error)  # 'the text is longer than the maximum length of 128 code points'
  ```

- **An `int` is held to it twice**: in its text, and in the digits it has when written out with no
  exponent. So `1e400` is refused though it is short, and the message says which:

  ```python
  try:
      NumberParser(allow_integral_decimals=True).parse_int("1e400")
  except NumberConstraintError as error:
      error.constraint  # 'MAX_LENGTH'
      str(error)  # 'the value has more than 128 digits when it is written out with no exponent'
  ```

- **A `Decimal` is held to its exponent instead**, IEEE 754 decimal128's: the power of ten of its
  leading digit lies from -6,176 to 6,144, subnormals included. A value past either end is refused
  as the limit `EXPONENT`, a `NumberLimitError` whose `bound` is the end it passed and whose `index`
  is `None`, which no option moves. It is judged from the text's digits and exponent, before the
  `Decimal` is made, after the length and before the bounds and the step, so `1e1000000000` costs no
  more than `1e6145`. `1e200`, `1e1024` and `1e-6176` are read at the default length. A zero is read
  whatever its exponent, with its places clamped to 0 to 6,176: `0e-9999` is `Decimal('0E-6176')`.

  ```python
  try:
      NumberParser().parse_decimal("1e6145")
  except NumberLimitError as error:
      error.limit  # 'EXPONENT'
      error.bound  # 6144
      str(error)  # 'the exponent of the value is outside the range of decimal128, -6176 to 6144'
  ```

- **It bounds the text and not the value.** `1e12` is four code points. A caller who wants no
  large number sets `max`.
- **A scan has no limit.** It builds nothing.
- **A text past 1,024 is not read by this library**, and no option lifts that. It takes a parser of
  one's own.

## The value

```python
from decimal import Decimal

price = NumberParser(min=0, max=Decimal("999.99"), multiple_of=Decimal("0.01"))
price.parse_decimal("19.90")  # Decimal('19.90')
price.try_parse_decimal("19.905")  # None
```

- **A bound judges the number that the text writes**, and not the `float` it is read to:

  ```python
  low = NumberParser(max=Decimal("0.3"))
  low.parse_float("0.3")  # 0.3
  low.try_parse_float("0.30000000000000001")  # None
  ```

- **A bound is an `int` or a `Decimal`.** A `float` is a `TypeError`, since `0.3` is not three
  tenths.
- **Options that no number meets make no parser**, and raise a plain `ValueError`.
- **A decimal is not read to an `int`**, unless `allow_integral_decimals` reads one whose value is
  an integer:

  ```python
  NumberParser().try_parse_int("1e3")  # None
  NumberParser(allow_integral_decimals=True).parse_int("1e3")  # 1000
  ```

- **A `float` past the greatest is an infinity**, as IEEE 754 rounds it. `refuse_overflow` refuses
  it instead, as the constraint `REFUSE_OVERFLOW`, which has no index and no bound:

  ```python
  NumberParser().parse_float("1e999")  # inf
  NumberParser(refuse_overflow=True).try_parse_float("1e999")  # None
  ```

- **A binary32 is rounded once**, from the exact number. A `float` rounded again is sometimes
  another.
- **A `Decimal` is exact, and keeps its places**, whatever the precision of the caller's context. A
  zero has no sign there. `-0` read to a `float` is `-0.0`.
- **A special value is read to a `float` alone.** A NaN breaks every bound.

A binary128 and a binary256, `float128` and `float256`, are not supported. That is a decision on
what the library is for. Both are rare in data interchange, and call for handling of the caller's
own, and Python has no built-in type for either. In place of them, the form of a number holds its
text whole, whatever its exponent. Its exact decimal covers a binary128's range, which goes to about
1.19e4932, and not a binary256's: its exponent is held to decimal128's.

## The form

A form holds each part as written, its separators among them, and what it is worth:

```python
from ltr8.number import BasedIntegerForm, FloatForm, IntegerForm, SpecialValueForm


def describe(text: str) -> str:
    match grammar.parse(text):
        case IntegerForm() as form:
            return f"the integer {form.value}"
        case BasedIntegerForm() as form:
            return f"{form.value}, in base {form.radix}"
        case FloatForm() as form:
            return f"{form.unscaled} over ten to the {form.scale}"
        case SpecialValueForm() as form:
            return form.special


describe("1_000")  # 'the integer 1000'
describe("0xff")  # '255, in base 16'
describe("-1.50e-9000")  # '-150 over ten to the 9002'
```

A rational's form is a `RationalForm`, whose `to_fraction()` gives a `fractions.Fraction`. A complex
number's is a `ComplexForm`, whose `to_complex()` gives an exact `Complex`, since Python's `complex`
is of two floats:

```python
grammar.parse_rational("-6/4").to_fraction()  # Fraction(-3, 2)
grammar.parse_complex("3-4.50i").to_complex()  # Complex(real=Decimal('3'), imag=Decimal('-4.50'))
```

**Two forms are equal where each part is written alike**, and `1.5` and `1.50` are two forms. A
form holds no limit of the grammar that read it: `1e500` is the same form under any `max_length`.

Only a grammar makes a form.

## Rules a newcomer meets

- **A read takes a part of a larger text**, by `pos` and `endpos`, as `re.Pattern.match` does. It
  copies none of the rest. The whole part has to be a number, and an index counts from the start of
  the text:

  ```python
  document = "[12, 3.5e2]"
  end = grammar.scan(document, 5)
  end  # 10
  parser.parse_float(document, 5, end)  # 350.0
  ```

- **A scan never gives back what it took.** `1.x` is refused at its `x`, and is not read as `1`.
  `01` is the number `0`, which ends at 1.
- **`json` can read by a parser of yours.** It passes each number of its own grammar:

  ```python
  import json

  exact = NumberParser(max=1_000_000)
  json.loads('{"a": 1.10}', parse_float=exact.parse_decimal)  # {'a': Decimal('1.10')}
  ```

- **The reasons are four**: `CHARACTER`, `END`, `DECIMAL` and `SPECIAL_VALUE`. A constraint is the
  name of its option in upper case, such as `EXCLUSIVE_MIN`, or `REFUSE_OVERFLOW`; its `bound` is
  the figure of `MIN_LENGTH` or `MAX_LENGTH`, and `None` for every other. A limit is `EXPONENT` or
  `RANGE`, an `int64`'s range, with the end it passed as `bound`. The reason, the index, the
  constraint and the limit are the same in every port, and a message is this port's own. A minor
  version may add a reason, a constraint or a limit; a caller that matches every one keeps a
  default arm.
- **A refusal can be logged whatever the text.** Its message states the reason, the index and,
  for a length, the limit, and shows no character of the text. No attribute holds the text. The
  traceback of an error that was caught does hold it, as any exception's does. A caller who keeps
  errors drops that with `error.with_traceback(None)`.
- **An argument of the wrong type is a `TypeError`**, also from a read whose name begins `try_`. A
  text is a `str`, so bytes are decoded first.
- **`format_float` writes a `float` so that it reads back.** A finite one is as `repr` writes it. A
  NaN is `.nan` and an infinity `+.inf` or `-.inf`, which take `allow_special_values` and
  `allow_plus_sign` to read.

## Speed

A scan takes time in line with the number it finds, and a document's numbers time in line with the
document. Every other read is of at most 1,024 code points. Measured on Python 3.15, on one
machine, and only indicative:

| Read                                                        |            Time | Python's own |
| ----------------------------------------------------------- | --------------: | -----------: |
| `parse_int64("12345")`                                      |          0.7 µs | `int`, 0.03 µs |
| `parse_float("-1234.56")`                                   |          0.7 µs | `float`, 0.04 µs |
| `parse_decimal("-1234.56")`                                 |          1.0 µs | `Decimal`, 0.08 µs |
| `parse_float32("-1234.56")`                                 |          1.5 µs |              |
| `parse("-1234.56")`, to its form                            |          1.1 µs |              |
| 1,024 digits, to a `float`, a `Decimal` and an `int`        |  2.4, 26, 10 µs |              |
| The slowest found: 1,024 characters to a binary32, with the widest bounds and step | 880 µs |              |
| `scan`, each of the 400,000 numbers of 4 MB                 |          0.8 µs |              |

## Conformance

The library passes every case of the project's conformance suite that it asks, kept at the hub, at
the commit its file `SUITE_PIN` names. It skips the 779 cases of the capability `octets`, which a
port that reads no octets lacks, and runs the other 7,223. A `bytes` is a `TypeError` here.

## Building

```
python -m pip install --group dev    # pip 25.1 or later
ruff check
ruff format --check
mypy
scripts/fetch-suite.sh               # fetches the project's conformance suite into .suite/
pytest
python tests/pure_decimal.py         # the tests again, with the decimal module that is in Python
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment and imports it
```

The tests include the conformance suite, and fail where it is not fetched. They also run the
examples of this page.

## Issues and contributions

This library is the Python port of the ltr8-number project, whose hub is
[ltr8-io/ltr8-number](https://github.com/ltr8-io/ltr8-number). Every port at the same `MAJOR.MINOR`
has the same surface and gives the same answers; the patch is each port's own. The project's
documentation is published at https://ltr8.io.

A problem with this library is reported at the hub's
[issues](https://github.com/ltr8-io/ltr8-number/issues). Pull requests are not accepted here: the
ports must stay in conformance, so a change is made by the project across every port at once, from
an issue at the hub, which a pull request to one port cannot do. The hub's
[CONTRIBUTING.md](https://github.com/ltr8-io/ltr8-number/blob/main/CONTRIBUTING.md) gives the policy
in full.

## Origin

`ltr8-number` was written for [TSON](https://tson.io) (Typed Schema Object Notation), whose
documents and schemas hold numbers of these forms. Like every port of the project, it knows nothing
of TSON and is useful without it.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](https://github.com/ltr8-io/ltr8-number-python/blob/main/LICENSE).
