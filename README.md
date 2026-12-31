# ltr8-number

`ltr8-number` reads a number's text in full, against a grammar the caller sets, and gives its form
as written or its exact value; and it writes a value back as a text that the same format reads.
With no option the grammar is exactly the `number` of
[RFC 8259](https://www.rfc-editor.org/rfc/rfc8259), JSON's. Its switches admit more: a plus sign, a
leading point, digit separators, integers in hexadecimal, octal and binary, leading zeros, and the
special values `.nan` and `.inf` of YAML 1.2.2's core schema. Others admit less: no exponent, and
bounds on the runs of digits. It also reads a rational, a complex number and C99's hexadecimal
float.

Python's own `int`, `float` and `Decimal` each read a text too, and each by a grammar of its own.
All three take space around a number, and the digits of every script. This library takes what its
grammar says and nothing else. It says why and where it refuses a text, and it judges a bound by
the exact number, or by the `float` that a float's bound rounds to.

It is the Python port of the ltr8-number project, whose hub is
[ltr8-io/ltr8-number](https://github.com/ltr8-io/ltr8-number). Every port reads, writes and refuses
alike, by the project's conformance suite.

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

A format reads a text to a value of Python's own, and writes the value back:

```python
from decimal import Decimal

from ltr8.number import DecimalFormat, FloatFormat, IntegerFormat

IntegerFormat.STANDARD.read("1200")  # 1200
FloatFormat.STANDARD.read("0.1")  # 0.1
DecimalFormat.STANDARD.read("1.50")  # Decimal('1.50')
FloatFormat.STANDARD.write(1e21)  # '1e+21'
DecimalFormat.STANDARD.write(Decimal("1.50"))  # '1.50'

based = IntegerFormat(allow_separators=True, allow_radix_prefixes=True)
based.read("1_000_000")  # 1000000
based.read("0xff")  # 255
based.write(255)  # '255'
```

A text that is refused raises a `ValueError` that says why and where:

```python
from ltr8.number import NumberConstraintError, NumberLimitError, NumberSyntaxError

positive = FloatFormat(min=0)
try:
    positive.read("1.x")
except NumberSyntaxError as error:
    error.reason  # 'CHARACTER'
    error.index  # 2
    str(error)  # 'no number goes on at index 2'

try:
    positive.read("-1")
except NumberConstraintError as error:
    error.constraint  # 'MIN'

try:
    IntegerFormat.STANDARD.read_int64("9223372036854775808")
except NumberLimitError as error:
    error.limit  # 'RANGE'
    error.bound  # 9223372036854775807
    error.index  # 0
```

Beside each read is one whose name begins `try_`, for a caller who wants no exception, and one that
answers whether:

```python
positive.try_read("1.5")  # 1.5
positive.try_read("1.x")  # None
positive.is_valid("-1")  # False
positive.is_writable(-1.0)  # False
```

## The public surface

Everything is in `ltr8.number`. A format reads and writes one type, under one set of options:

| Format           | Reads to, and writes                                     | Its own options                        |
| ---------------- | -------------------------------------------------------- | -------------------------------------- |
| `IntegerFormat`  | an `int`                                                 | `allow_integral_decimals`, `size`, the bounds |
| `DecimalFormat`  | an exact `decimal.Decimal`                               | `size`, the bounds                     |
| `FloatFormat`    | the nearest `float`, of the `width` `binary64` or `binary32` | `width`, `refuse_overflow`, `size`, the bounds |
| `RationalFormat` | a `fractions.Fraction`, from `-6/4`                      | none                                   |
| `ComplexFormat`  | an exact `Complex`, from `3-4.5i`                        | none                                   |

Each takes the options of the grammar as well (A grammar, below). The bounds are `min`,
`exclusive_min`, `max`, `exclusive_max` and `multiple_of`. Each format has these, where `fmt` is
one:

| Task                                               | Name                                                           |
| -------------------------------------------------- | -------------------------------------------------------------- |
| The format of no option                            | `IntegerFormat.STANDARD`, equal to `IntegerFormat()`, and so for each |
| Read a value, and raise a refusal                  | `fmt.read(text, /, pos=0, endpos=sys.maxsize)`                 |
| Read it, with `None` in place of a refusal         | `fmt.try_read`                                                 |
| Read the text as it was given, judged as a value   | `fmt.read_str`, `fmt.try_read_str`                             |
| Whether a text is a value the format reads         | `fmt.is_valid`                                                 |
| Write a value                                      | `fmt.write(value)`, a `str`                                    |
| Write a text as it is given, where it is read      | `fmt.write_str(text)`                                          |
| Whether a write would write                        | `fmt.is_writable(value)`, `fmt.is_writable_str(text)`          |
| A refusal of your own                              | `IntegerFormat.ReadRefusal`, `IntegerFormat.WriteRefusal`, and so for each; the library's are `DEFAULT_READ_REFUSAL` and `DEFAULT_WRITE_REFUSAL` |
| Each option                                        | `fmt.allow_separators`, `fmt.max_length`, `fmt.min`, and so on |

And these of one format each:

| Task                                               | Name                                                           |
| -------------------------------------------------- | -------------------------------------------------------------- |
| An `int` of 64 bits, signed or unsigned            | `IntegerFormat.read_int64`, `read_uint64`, and `try_` of each  |
| A hexadecimal float, `0x1.8p3`, of the width       | `FloatFormat.read_hex_float`, `try_read_hex_float`, `is_valid_hex_float` |
| Read a rational's terms, or a complex number's parts, into a value of your own | `read_value(text, value, /, pos=0, endpos=sys.maxsize)`, `try_read_value` |
| Write a rational of two terms, a complex number of two parts | `write_value(first, second)`, `is_writable_value`    |
| Write a `Decimal` as plain text to a number of places | `DecimalWriter(max_fraction_digits=…, min_fraction_digits=…, rounding=…, max_integer_digits=…)`, `write(value)` |

`NumberGrammar` says what texts are numbers, and reads one to its form:

| Task                                       | Name                                                              |
| ------------------------------------------ | ----------------------------------------------------------------- |
| Make a grammar                             | `NumberGrammar(allow_plus_sign=…, …, max_length=…)`, of the options below |
| Read a number to its form                  | `parse`, `try_parse`                                              |
| Whether a text is a number                 | `is_valid`                                                        |
| Read a rational, `-6/4`                    | `parse_rational`, `try_parse_rational`                            |
| Read a complex number, `3-4.5i`            | `parse_complex`, `try_parse_complex`                              |
| Where a number in a larger text ends       | `scan`, `try_scan`                                                |

The rest:

| Task                                       | Name                                                              |
| ------------------------------------------ | ----------------------------------------------------------------- |
| The form of a number                       | `NumberForm`: `IntegerForm`, `BasedIntegerForm`, `FloatForm` or `SpecialValueForm` |
| The form of a rational, of a complex       | `RationalForm`, `ComplexForm`                                     |
| The value that a form is                   | `value`, `to_decimal()`, `to_float()`, `to_fraction()`, `to_complex()` |
| An exact complex number                    | `Complex`, of two `Decimal`s                                      |
| An integer's size                          | `IntegerSize(bits=…, signed=…)`: `bits`, `signed`, `least`, `greatest` |
| A refusal                                  | `NumberSyntaxError`: `reason`, `index`; `NumberConstraintError`: `constraint`, `bound`, `signed`, `count`; `NumberLimitError`: `limit`, `bound`, `index`; each a `NumberParserError` |
| A float no binary32 holds, to write as one | `NumberTextError`: `reason`, `WIDTH`; a `ValueError`, and no `NumberParserError` |
| The types of those names, to annotate with | `Reason`, `Constraint`, `Limit`, `TextReason`, `Width`, `Rounding`; and of a form's parts, `Sign`, `Radix` |
| Write a `float` as text that reads back    | `format_float(value)`                                             |

Every option is passed by keyword. A grammar, a format, a size and a writer are immutable, hashable
and equal to another of the same options and refusals, and they pickle where their refusals do; the
library's do. Make one, keep it, and share it between threads. A format made again from its
options, `IntegerFormat(**{name: getattr(fmt, name) for name in names})`, is equal to it, with the
same refusals given.

### The calls of 1.0.0, and those that take their place

| 1.0.0                                      | Now                                                          |
| ------------------------------------------ | ------------------------------------------------------------ |
| `NumberParser(grammar, allow_integral_decimals=…, refuse_overflow=…, min=…, …)` | a format of the type, taking the grammar's options and its own: `IntegerFormat(allow_separators=True, min=0)` |
| `parser.parse_int`, `parse_int64`          | `IntegerFormat(…).read`, `read_int64`                        |
| `parser.parse_decimal`                     | `DecimalFormat(…).read`                                      |
| `parser.parse_float`, `parse_float32`      | `FloatFormat(…).read`, `FloatFormat(width="binary32", …).read` |
| `parser.parse_hex_float`, `parse_hex_float32` | `FloatFormat(…).read_hex_float`, of the width              |
| `try_parse_` of each                       | `try_read` of each                                           |
| `str(value)`, `repr(value)`, `format_float(value)` | `fmt.write(value)`, which refuses what the options refuse |
| `format_float(math.inf)`, `'+.inf'`        | `'.inf'`, which reads with `allow_special_values` alone      |
| `NumberConstraintError.args`, `(message, constraint, bound)` | `(message, constraint, bound, signed, count)`: `signed` of `SIZE` alone, `count` of a length alone |
| `"the value is below the parser's min"`, and so for each bound | `"the value is below the format's min"`, and so for each |
| `REFUSE_OVERFLOW`, `"the value at index 0 rounds to an infinity"` | `"the value rounds to an infinity"`; and a float format that reads no special value refuses it, `refuse_overflow` or not |
| `.nan` and `.inf` refused `CHARACTER` without `allow_special_values`, at the character after a sign, by a read and by `scan`, whole or followed by more, `.nan,` and `.infx` | `NAN` and `INFINITY`, at the start |
| a float's bound judged by the exact number | rounded once to the width, and judging the `float`           |
| `ComplexForm.imag`, always a part          | `None` of a real alone, `2`, which `parse_complex` reads as a complex of no imaginary part |
| `grammar.parse_complex("2")`, refused      | a `ComplexForm` of a real alone; `ComplexFormat.read("2")` is `Complex(2, 0)` |

`NumberGrammar`'s five switches, its lengths, its reads and the forms keep their names. Two forms
are equal only where both are of the same type.

## A value of your own, and a refusal of your own

A rational's read hands its two terms to a function of yours, as written: the numerator with its
sign and the denominator, each an `int`. A complex number's hands its two parts, each a `Decimal`
with its places. The function is called once, after the text is judged, and never for a text
refused, and it may not answer `None`. `write_value` takes the same two back, and writes them as
given:

```python
from ltr8.number import ComplexFormat, RationalFormat

RationalFormat.STANDARD.read("-6/4")  # Fraction(-3, 2)
terms = RationalFormat.STANDARD.read_value("-6/4", lambda n, d: (n, d))
terms  # (-6, 4)
RationalFormat.STANDARD.write_value(*terms)  # '-6/4'
RationalFormat.STANDARD.write(RationalFormat.STANDARD.read("-6/4"))  # '-3/2'

ComplexFormat.STANDARD.read("3-4.50i")  # Complex(real=Decimal('3'), imag=Decimal('-4.50'))
ComplexFormat.STANDARD.read_value("3-4.50i", lambda real, imag: imag)  # Decimal('-4.50')
ComplexFormat.STANDARD.write_value(Decimal(42), Decimal(0))  # '42+0i'
```

A format made with a `read_refusal` or a `write_refusal` of yours raises what its methods answer, in
place of the library's errors. Each method answers an exception, and is called only where a read or
a write refuses, never by a quiet read or a check. A read refusal's are handed the very text it was
given, the range read and the format, and then what the library's error holds; a write refusal's the
text it would have written, or the text given to `write_str`, and never the value. A length's
method is handed the format, the constraint, the count and the bound alone, since a text past the
length is not built. A limit's method is handed the limit, its figure and an index, of a read and of
a write, as the library's `NumberLimitError` holds them: the index is `None` where the limit names
no place, as `EXPONENT` names none. Unlike the library's errors, yours may quote the text:

```python
class Quoting:
    def syntax(self, text, pos, endpos, fmt, reason, index):
        return ValueError(f"{text[pos:endpos]!r} is no number: {reason} at {index}")

    def length(self, text, pos, endpos, fmt, constraint, count, bound):
        return ValueError(f"{count} code points, past {bound}")


quoting = RationalFormat(read_refusal=Quoting())
try:
    quoting.read("1/x")
except ValueError as error:
    str(error)  # "'1/x' is no number: CHARACTER at 2"
```

Each format's protocols name the methods it calls: `syntax` and `length` of every format; `size`,
`bound` and `limit` of an integer's read; `bound` and `limit` of a decimal's; `bound` and
`constraint` of a float's, and `unwritable` of its write; `limit` of a complex number's. A refusal
that lacks one is a `TypeError` where the format is made.

## A grammar

| Option                       | Does                                                              |
| ---------------------------- | ----------------------------------------------------------------- |
| `allow_plus_sign`            | admits `+1`                                                       |
| `allow_leading_point`        | admits `.5`                                                       |
| `allow_separators`           | admits `1_000`, a `_` between two digits                          |
| `allow_radix_prefixes`       | admits `0xff`, `0o17`, `0b11`, the prefix in lower case           |
| `allow_special_values`       | admits `.nan`, and `.inf` and `.infinity` with a sign or none     |
| `allow_leading_zeros`        | admits `007` and `-00.5`                                          |
| `refuse_exponent`            | refuses `1e3`                                                     |
| `max_integer_digits`         | refuses more digits before a point, or in an integer, 1 to 1,024  |
| `max_decimal_integer_digits` | refuses more digits before a decimal's point, 1 to `max_integer_digits` |
| `max_fraction_digits`        | refuses more digits after a point, 1 to 1,024                     |
| `min_length`, `max_length`   | the least and the greatest length of the text, in code points     |

Each switch is off unless it is `True`, and off is RFC 8259's reading. `1.` is refused under every
grammar, and so is any space. A bound on digits is a syntax refusal, `CHARACTER`, at the first
digit past it:

```python
from ltr8.number import NumberGrammar

try:
    NumberGrammar(max_integer_digits=3).parse("1234")
except NumberSyntaxError as error:
    (error.reason, error.index)  # ('CHARACTER', 3)
NumberGrammar(allow_leading_zeros=True).parse("007")  # IntegerForm(sign=None, digits='007')
NumberGrammar(refuse_exponent=True).try_parse("1e3")  # None
```

The bounds on digits hold no rational, complex number or hexadecimal float, and no based integer.

## The length of a text

| What is read                                         | Greatest length by default | Upper bound |
| ---------------------------------------------------- | -------------------------: | ----------: |
| A number, a rational, a complex, a hexadecimal float |                        128 |       1,024 |

The limit is this library's, and no standard's. It protects a program that takes texts from
elsewhere and sets no limit of its own. It counts code points, so that every port refuses the same
texts whatever the width of a character: a `str` is a sequence of them, and a lone surrogate is
one. A text that is not ASCII is not a number, so the count rarely settles more than a refusal for
the length. A caller who needs longer ones says so in the format:

```python
long = IntegerFormat(max_length=1_024)
long.read("9" * 1_000) == 10**1_000 - 1  # True
```

- **The length is judged first**, before any character is read. A text past it is refused as a
  `NumberConstraintError` whose constraint is `MAX_LENGTH`, and whose `count` is the text's length.
  `min_length` sets the least length in the same way. The message states the limit, in code
  points:

  ```python
  try:
      IntegerFormat.STANDARD.read("9" * 129)
  except NumberConstraintError as error:
      (error.constraint, error.bound, error.count)  # ('MAX_LENGTH', 128, 129)
      str(error)  # 'the text is longer than the maximum length of 128 code points'
  ```

- **A write is held to it too**, by the text it would write, which it counts and does not build:

  ```python
  try:
      IntegerFormat(max_length=4).write(-12345)
  except NumberConstraintError as error:
      (error.constraint, error.bound, error.count)  # ('MAX_LENGTH', 4, 6)
  ```

- **An `int` is held to it twice**: in its text, and in the digits it has when written out with no
  exponent. So `1e400` is refused though it is short, with no count, and the message says which:

  ```python
  try:
      IntegerFormat(allow_integral_decimals=True).read("1e400")
  except NumberConstraintError as error:
      (error.constraint, error.bound, error.count)  # ('MAX_LENGTH', 128, None)
      str(error)  # 'the value has more than 128 digits when it is written out with no exponent'
  ```

- **A `Decimal` is held to its exponent instead**, IEEE 754 decimal128's: the power of ten of its
  leading digit lies from -6,176 to 6,144, subnormals included. A value past either end is refused
  as the limit `EXPONENT`, a `NumberLimitError` whose `bound` is the end it passed and whose `index`
  is `None`, which no option moves. It is judged from the text's digits and exponent, before the
  `Decimal` is made, after the length and before the bounds and the step, so `1e1000000000` costs
  no more than `1e6145`. A zero is read whatever its exponent, with its places clamped to 0 to
  6,176: `0e-9999` is `Decimal('0E-6176')`. A write is held to the same limit.

  ```python
  try:
      DecimalFormat.STANDARD.read("1e6145")
  except NumberLimitError as error:
      (error.limit, error.bound, error.index)  # ('EXPONENT', 6144, None)
      str(error)  # 'the exponent of the value is outside the range of decimal128, -6176 to 6144'
  ```

- **It bounds the text and not the value.** `1e12` is four code points. A caller who wants no
  large number sets `max`.
- **A scan has no limit.** It builds nothing.
- **A text past 1,024 is not read by this library**, and no option lifts that. It takes a parser of
  one's own.

## The value

```python
price = DecimalFormat(min=0, max=Decimal("999.99"), multiple_of=Decimal("0.01"))
price.read("19.90")  # Decimal('19.90')
price.try_read("19.905")  # None
```

- **A bound is an `int` or a `Decimal`.** A `float` is a `TypeError`, since `0.3` is not three
  tenths. A bound judges the number that the text writes, exactly, for an `int` and a `Decimal`.
- **A float's bound is rounded once to the width**, and judges the `float` read. So a text whose
  `float` is the bound's is at the bound. The option answers the bound as given:

  ```python
  low = FloatFormat(max=Decimal("0.3"))
  low.read("0.30000000000000001")  # 0.3
  low.try_read("0.30000000000000004")  # None
  low.max  # Decimal('0.3')
  ```

  A bound that rounds to an infinity, and bounds that leave no `float` between them, make no
  format.
- **Options that no number meets make no format**, and raise a plain `ValueError`.
- **An integer's size is bits and signedness.** A value outside it is refused as the constraint
  `SIZE`, whose `bound` is the bits and whose `signed` is the signedness. An unsigned size runs from
  0 to 2\*\*bits - 1, from 1 bit to 3,401. A bound outside the size makes no format. A decimal and a
  float read under a size as under none:

  ```python
  from ltr8.number import IntegerSize

  byte = IntegerFormat(size=IntegerSize(bits=8, signed=False))
  byte.read("255")  # 255
  try:
      byte.read("256")
  except NumberConstraintError as error:
      error.args  # ('the value is outside the unsigned size of 8 bits', 'SIZE', 8, False, None)
  ```

- **`read_int64` and `read_uint64` are of a limit**, and no option: a value past 64 bits is the
  limit `RANGE`, whose `bound` is the end passed and whose `index` is the value's start. The suite
  asks both of an integer format, as it asks `size` of `IntegerFormat.read`.
- **A decimal is not read to an `int`**, unless `allow_integral_decimals` reads one whose value is
  an integer:

  ```python
  IntegerFormat.STANDARD.try_read("1e3")  # None
  IntegerFormat(allow_integral_decimals=True).read("1e3")  # 1000
  ```

- **A `float` past the greatest is an infinity**, as IEEE 754 rounds it, where the format reads the
  special values. Where it reads none, or under `refuse_overflow`, it is refused as the constraint
  `REFUSE_OVERFLOW`, which has no bound:

  ```python
  FloatFormat(allow_special_values=True).read("1e999")  # inf
  FloatFormat.STANDARD.try_read("1e999")  # None
  ```

- **A binary32 is rounded once**, from the exact number. A `float` rounded again is sometimes
  another.
- **A NaN is compared with no bound.** A float format with a bound or a step refuses it, `NAN`.
- **A `Decimal` is exact, and keeps its places**, whatever the precision of the caller's context. A
  zero has no sign there. `-0` read to a `float` is `-0.0`.

A binary128 and a binary256 are not supported. That is a decision on what the library is for. Both
are rare in data interchange, and call for handling of the caller's own, and Python has no built-in
type for either. In place of them, the form of a number holds its text whole, whatever its exponent.
Its exact decimal covers a binary128's range, which goes to about 1.19e4932, and not a binary256's:
its exponent is held to decimal128's.

## A write

A write spells the value, and then judges the text as its read would: a text the read would refuse
is refused, with the read's reason, index, constraint and figures, and one it reads reads back to
the value. Nothing is rounded. The same value is, of an `int`, a `Fraction` and a `Complex`, an
equal one; of a `float`, the same bits, and of a NaN any NaN; of a `Decimal`, an equal number, of
the same exponent wherever a read under the same options gives it back: not of a positive power of
ten under `refuse_exponent`, `1000`, nor of a zero no read gives, `0` of a positive exponent and
`0e-6176` of one below it. `write_str` and `read_str` answer a text that the format reads as it is
given.

- **A `float` is written as ECMAScript writes a number**: its fewest digits, plain from 10\*\*-6 to
  10\*\*21, and with an exponent beyond, a lowercase `e` and a sign before a positive one. `-0.0` is
  `-0`. A NaN is `.nan`, the infinities `.inf` and `-.inf`, which a format reads with
  `allow_special_values` alone, and which one without it refuses.
- **A binary32's format writes the fewest digits of its own width**, and a `float` that no binary32
  holds exactly is refused by its `unwritable`, the library's a `NumberTextError` of `WIDTH`, a
  plain `ValueError`.
- **A `Decimal` is written with its scale kept**, by its own digits and exponent, a lowercase `e`:
  `1.50` is `1.50`, and `Decimal("1E+3")` is `1e+3`. A zero has no sign. A NaN and an infinity are
  refused as the read refuses their text, `NAN` or `INFINITY`, or `SPECIAL_VALUE` with the switch.
- **A number is rewritten, not refused, where its scale cannot be read back**: under
  `refuse_exponent` it is written plain, and is refused only where no spelling the format reads
  holds it, as by its length.
- **A `Fraction` is written in its lowest terms**, which is all it holds. `write_value` writes the
  terms it is given, `6/4`, with a denominator above zero, or raises a plain `ValueError`.
- **A `Complex` writes both parts**, `42+0i`, each as a `Decimal` is written.
- **An `int` is written in decimal**, with no leading zero.

```python
FloatFormat.STANDARD.write(-0.0)  # '-0'
FloatFormat.STANDARD.write(1e-7)  # '1e-7'
FloatFormat(refuse_exponent=True).write(1e21)  # '1000000000000000000000'
DecimalFormat(refuse_exponent=True).write(Decimal("1E+3"))  # '1000'
DecimalFormat.STANDARD.write(Decimal("-0.00"))  # '0.00'
FloatFormat(width="binary32").write(FloatFormat(width="binary32").read("0.1"))  # '0.1'
```

`DecimalWriter` writes a `Decimal` as plain text to a number of places, rounded exactly, with no
exponent: RFC 9651's setting is three places at most, one at least and twelve integer digits. A
value of more integer digits, once rounded, is refused as the constraint `MAX_INTEGER_DIGITS`, with
the figure as `bound`. A NaN, an infinity and a text longer than 2\*\*29 - 24 code points, the same
limit on every host, raise a plain `ValueError`:

```python
from ltr8.number import DecimalWriter

rfc_9651 = DecimalWriter(max_fraction_digits=3, min_fraction_digits=1, max_integer_digits=12)
rfc_9651.write(Decimal("-1.2345"))  # '-1.234'
rfc_9651.write(Decimal("-0.0004"))  # '0.0'
rfc_9651.write(Decimal("2"))  # '2.0'
DecimalWriter(max_fraction_digits=0, rounding="half_away_from_zero").write(Decimal("2.5"))  # '3'
```

**No context of the caller's changes an answer.** The library does no arithmetic and no comparison
of a `Decimal`, which the context would round or trap: it reads a value's digits and exponent by
`Decimal.as_tuple`, and writes the text itself. A signalling NaN is refused as any NaN, under every
trap.

## The form

A form holds each part as written, its separators among them, and what it is worth:

```python
from ltr8.number import BasedIntegerForm, FloatForm, IntegerForm, SpecialValueForm

grammar = NumberGrammar(allow_separators=True, allow_radix_prefixes=True)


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
number's is a `ComplexForm`, whose `to_complex()` gives an exact `Complex`:

```python
grammar.parse_rational("-6/4").to_fraction()  # Fraction(-3, 2)
grammar.parse_complex("3-4.50i").to_complex()  # Complex(real=Decimal('3'), imag=Decimal('-4.50'))
grammar.parse_complex("2").imag is None  # True
```

**Two forms are equal where each part is written alike**, and `1.5` and `1.50` are two forms. A
form holds no limit of the grammar that read it: `1e500` is the same form under any `max_length`.

Only a grammar makes a form.

## Rules a newcomer meets

- **A read takes a part of a larger text**, by `pos` and `endpos`, as `re.Pattern.match` does. It
  copies none of the rest. The whole part has to be a number, and an index counts from the start of
  the text. `pos` and `endpos` are each what the host takes as an index, by `operator.index`, as
  `re` takes them: an `int`, a `bool` among them, or an object of `__index__`:

  ```python
  document = "[12, 3.5e2]"
  end = NumberGrammar().scan(document, 5)
  end  # 10
  FloatFormat.STANDARD.read(document, 5, end)  # 350.0
  ```

- **A scan never gives back what it took.** `1.x` is refused at its `x`, and is not read as `1`.
  `01` is the number `0`, which ends at 1.
- **`json` can read by a format of yours.** It passes each number of its own grammar:

  ```python
  import json

  exact = DecimalFormat(max=1_000_000)
  json.loads('{"a": 1.10}', parse_float=exact.read)  # {'a': Decimal('1.10')}
  ```

- **Python's `complex` is neither read nor written.** It is of two binary floats, and a complex
  number of the suite is of two exact decimals, with their places: `Complex` holds those. A caller
  who wants a `complex` makes one of the two parts, as `float` rounds each.
- **The reasons are six**: `CHARACTER`, `END`, `DECIMAL`, `SPECIAL_VALUE`, `NAN` and `INFINITY`.
  `NAN` and `INFINITY` refuse a special value where the grammar reads none, and `SPECIAL_VALUE` one
  it reads to a type that holds none. A constraint is
  the name of its option in upper case, such as `EXCLUSIVE_MIN`, or `REFUSE_OVERFLOW`; its `bound`
  is the figure of `MIN_LENGTH`, `MAX_LENGTH`, `SIZE` and `MAX_INTEGER_DIGITS`, and `None` for every
  other. A limit is `EXPONENT` or `RANGE`, with the end it passed as `bound`. The reason, the index,
  the constraint, the count and the limit are the same in every port, and a message is this port's
  own. A minor version may add a reason, a constraint or a limit; a caller that matches every one
  keeps a default arm.
- **A refusal can be logged whatever the text.** Its message states the reason, the index and,
  for a length, the limit, and shows no character of the text. No attribute holds the text. The
  traceback of an error that was caught does hold it, as any exception's does. A caller who keeps
  errors drops that with `error.with_traceback(None)`.
- **An argument of the wrong type is a `TypeError`**, also from a read whose name begins `try_`. A
  text is a `str`, so bytes are decoded first: a `bytes`, a `bytearray` and a `memoryview` are each
  a `TypeError`, a released `memoryview` among them. A type is told by the object's own type, so an
  object whose `__class__` claims another is none. A value or a text of a subclass is read as the
  built-in value it holds, by the built-in type's own methods, and none of the subclass's.
- **`format_float` writes a `float` so that it reads back.** A finite one is as `repr` writes it. A
  NaN is `.nan` and an infinity `.inf` or `-.inf`, which take `allow_special_values` to read.

## Speed

A scan takes time in line with the number it finds, and a document's numbers time in line with the
document. Every other read is of at most 1,024 code points. Measured on Python 3.15, on one
machine, and only indicative:

| Call                                                        |            Time | Python's own |
| ----------------------------------------------------------- | --------------: | -----------: |
| `IntegerFormat.STANDARD.read_int64("12345")`                |          0.9 µs | `int`, 0.03 µs |
| `FloatFormat.STANDARD.read("-1234.56")`                     |          0.8 µs | `float`, 0.03 µs |
| `DecimalFormat.STANDARD.read("-1234.56")`                   |          1.2 µs | `Decimal`, 0.07 µs |
| `FloatFormat(width="binary32").read("-1234.56")`            |          1.6 µs |              |
| `NumberGrammar().parse("-1234.56")`, to its form            |          1.1 µs |              |
| 1,024 digits, to a `float`, a `Decimal` and an `int`        |   2.8, 26, 10 µs |              |
| `FloatFormat.STANDARD.write(-1234.56)`                      |          1.4 µs | `repr`, 0.1 µs |
| `DecimalFormat.STANDARD.write(Decimal("-1234.56"))`         |          2.0 µs | `str`, 0.03 µs |
| `scan`, each of the 400,000 numbers of 4 MB                 |          0.8 µs |              |

## Conformance

The library passes every case of the project's conformance suite that it asks, kept at the hub, at
the commit its file `SUITE_PIN` names, written to version 3 of the case format. It skips the 779
cases of the capability `octets`, which a port that reads no octets lacks, and runs the other
29,852. The suite's reader, `tests/hub/`, is the same in every Python port of the ltr8 family, and
`tests/hub_adapter.py` maps it onto this library.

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

This port was written from the hub's documents, its conformance suite and RFC 8259, with YAML
1.2.2's core schema for the special values, C99 for the hexadecimal float, IEEE 754 for the widths
and RFC 9651 for the writer's setting. `ltr8-number` was first written for
[TSON](https://tson.io) (Typed Schema Object Notation), whose documents and schemas hold numbers of
these forms. Like every port of the project, it knows nothing of TSON and is useful without it.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](https://github.com/ltr8-io/ltr8-number-python/blob/main/LICENSE).
