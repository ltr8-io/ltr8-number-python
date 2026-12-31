# Changelog

What each version of `ltr8-number` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## 1.1.0 - YYYY-MM-DD

The parser becomes five formats, each of which reads a text to one type and writes the type back,
under one set of options, for ltr8-io/ltr8-io-standards#99. The grammar gains the switches and the
bounds of ltr8-io/ltr8-number#71 and ltr8-io/ltr8-number#72, and the reads follow the hub's rules
since 1.0.0. Against 1.0.0 it removes released names and changes released answers.

What a caller of 1.0.0 loses:

- Breaking: `NumberParser` is removed, with its `parse_int`, `parse_int64`, `parse_decimal`,
  `parse_float`, `parse_float32`, `parse_hex_float` and `parse_hex_float32` and the `try_` of each,
  with no alias. A caller makes the format of the type with the grammar's options and the parser's:
  `IntegerFormat(...).read` and `read_int64`, `DecimalFormat(...).read`, `FloatFormat(...).read`,
  of the `width` `binary64` or `binary32`, and `FloatFormat(...).read_hex_float`. The README's
  table, The calls of 1.0.0, and those that take their place, names each.
- Breaking: the `args` of a `NumberConstraintError` grow from `(message, constraint, bound)` to
  `(message, constraint, bound, signed, count)`: `signed` is the signedness of a `SIZE`, and
  `count` the length of a text refused for `MIN_LENGTH` or `MAX_LENGTH`, each `None` otherwise.
  `("the text is longer than the maximum length of 128 code points", "MAX_LENGTH", 128)` becomes
  `("the text is longer than the maximum length of 128 code points", "MAX_LENGTH", 128, None, 129)`
  of a text of 129. A caller that unpacks `args` unpacks five; one that reads the attributes
  changes nothing.
- Breaking: the message of a bound's refusal names the format: `"the value is below the parser's
  min"` becomes `"the value is below the format's min"`, and so for `exclusive_min`, `max`,
  `exclusive_max` and `multiple_of`. `REFUSE_OVERFLOW`'s, `"the value at index 0 rounds to an
  infinity"`, becomes `"the value rounds to an infinity"`, since a write refuses it too.
- Breaking: `format_float(math.inf)` is `".inf"`, where it was `"+.inf"`, by ltr8-io/ltr8-number#95.
  It reads under `allow_special_values` alone.
- Breaking: a special value, `.nan`, `.inf` or `-.infinity`, under a grammar without
  `allow_special_values`, is refused `NAN` or `INFINITY` at its start, where it was `CHARACTER` at
  the character after its sign or none: by every read of it whole, and by `scan` of a text that
  opens with one and goes on, `.nan,` as `NAN` at 0 and `.infx` as `INFINITY` at 0. One given whole
  to a rational, a complex number or a hexadecimal float with the switch is refused
  `SPECIAL_VALUE` at 0, where it was `CHARACTER`.
- Breaking: `parse_complex` reads a real alone, `2`, which it refused: its `ComplexForm` has
  `imag` and `imag_sign` of `None`, and `to_complex()` gives an imaginary part of zero. A caller
  that took `imag` to be a `str` tests it first.
- Breaking: a float's bound is rounded once to the width, and judges the `float` read, by
  ltr8-io/ltr8-number#93, where 1.0.0 judged the text's exact number: under a `max` of `0.3`,
  `0.30000000000000001` is read. A bound that rounds to an infinity, and bounds with no `float`
  between them, make no format.
- Breaking: a float format that reads no special value refuses a finite text that rounds to an
  infinity, `REFUSE_OVERFLOW`, with `refuse_overflow` or without; 1.0.0 read `1e999` as `inf`.
- Breaking: a NaN is compared with no bound: a float format with a bound or a step refuses `.nan`
  as `NAN` at its start, where 1.0.0 refused it for the bound.

What it gains:

- `IntegerFormat`, `DecimalFormat`, `FloatFormat`, `RationalFormat` and `ComplexFormat`: each an
  immutable object, made by keyword, that reads a text to an `int`, a `decimal.Decimal`, a `float`,
  a `fractions.Fraction` or a `Complex`, and writes one back. `STANDARD` is each's format of no
  option. Each has `read`, `try_read`, `read_str`, `try_read_str` and `is_valid`; `write`,
  `write_str`, `is_writable` and `is_writable_str`; and `read_refusal` and `write_refusal`. An
  integer format adds `read_int64` and `read_uint64`, a float format `read_hex_float`, and a
  rational and a complex format `read_value`, which hands the two terms or parts, as written, to a
  function of the caller's, and `write_value` of the two.
- A write: a float in ECMAScript's layout, its fewest digits and `-0` kept, a binary32 of its own
  width; a decimal with its scale kept and a lowercase `e`; a complex number with both parts; a
  rational in its terms; each held to the format's options by the read of the text it would write.
  Under `refuse_exponent` a number is written plain, and refused only where no text the format reads
  holds it. A `float` that no binary32 holds, written by a format of that width, is refused by the
  write refusal's `unwritable`, the library's a `NumberTextError` of the reason `WIDTH`.
- `IntegerSize(bits=..., signed=...)`, an integer's size, from 1 bit to 3,401, judged as the
  constraint `SIZE`, and `read_uint64`, of the limit `RANGE` from 0 to 2\*\*64 - 1.
- The grammar's switches `allow_leading_zeros` and `refuse_exponent`, and its bounds on runs of
  digits, `max_integer_digits`, `max_decimal_integer_digits` and `max_fraction_digits`, each a
  syntax refusal at the first digit past it. Each format takes them.
- `DecimalWriter`, which writes a `Decimal` as plain text to a number of places, rounded exactly,
  with `max_fraction_digits`, `min_fraction_digits`, `rounding` and `max_integer_digits`; a value of
  more integer digits is refused as the constraint `MAX_INTEGER_DIGITS`. A text longer than
  2\*\*29 - 24 code points is a plain `ValueError`, the same limit on every host.
- `<Type>Format.ReadRefusal` and `<Type>Format.WriteRefusal`, the methods a refusal of the caller's
  has, and `DEFAULT_READ_REFUSAL` and `DEFAULT_WRITE_REFUSAL`, the library's.
- The reasons `NAN` and `INFINITY`, the constraints `SIZE` and `MAX_INTEGER_DIGITS`, the reason
  `WIDTH` of `TextReason`, and the types `Width` and `Rounding`.
- Every public class, the formats' protocols among them, reports `ltr8.number` as its module.

What changed:

- A type is told by the object's own type, and not by its `__class__`: an object that claims to be
  a `str`, an `int`, a `bool`, a `Decimal` or an `IntegerSize` and is not one is a `TypeError`, and
  a form and a `Complex` are equal only to one of their own type.
- A value or an option of a subclass of `int`, `Decimal`, `float`, `Fraction` or `str` is read as
  the built-in value it holds, by the built-in type's methods; a text of a subclass of `str` is
  read so in every read.
- A float format whose bounds hold the greatest finite float of either sign, with a step, makes
  no format where no multiple of the step rounds to a float within the bounds. Beside the greatest,
  the range ends at 2\*\*1024 - 2\*\*970 of a binary64 and 2\*\*128 - 2\*\*103 of a binary32,
  where a value rounds to the infinity. Before this fix, the unreleased format took any range there
  to hold a multiple: under a `min` and a `max` of `1.7976931348623157e308` and a `multiple_of` of
  `1e308` it made a format. No released answer moves: 1.0.0 had `multiple_of` for floats, and made
  no parser of these bounds and steps either, since it judged the bounds' exact values.
- Breaking, of the unreleased formats: the `limit` of `DecimalFormat`'s and `ComplexFormat`'s
  `ReadRefusal` and `WriteRefusal` is handed an index after the bound, as
  `IntegerFormat.ReadRefusal.limit` is: `None`, since `EXPONENT` names no place in the text. A
  caller's refusal takes the parameter. The library's own refusals take it too: the `index` of
  `DEFAULT_READ_REFUSAL.limit` is required, where it was optional, and `DEFAULT_WRITE_REFUSAL.limit`
  gains a required `index`, so a caller that passes a call on to either with the earlier arguments
  gets a `TypeError`. A caller's `limit` without the parameter still makes a format, and the read
  or the write that reaches the limit raises Python's `TypeError` where it calls it.
  `NumberLimitError` answers as it did. For ltr8-io/ltr8-io-standards#118.

## 1.0.0 - 2026-12-17

The first release ([#29](https://github.com/ltr8-io/ltr8-number/issues/29)). It reads a number's
text in full, against a grammar the caller sets, from the `number` of RFC 8259 to wider forms other
standards define, and gives its form as written and its exact value. It needs Python 3.11 or later,
and has no runtime dependency.

- `NumberGrammar(...)` takes five switches by keyword, each off until given: `allow_plus_sign`,
  `allow_leading_point`, `allow_separators`, `allow_radix_prefixes` and `allow_special_values`.
  `NumberGrammar()` reads exactly RFC 8259's `number`. A grammar reads a `number` to its form
  (`parse`, `try_parse`, `is_valid`), a `RationalForm` (`parse_rational`, `try_parse_rational`), a
  `ComplexForm` (`parse_complex`, `try_parse_complex`), and answers where the number that opens a
  text ends (`scan`, `try_scan`). Every read takes `pos` and `endpos`, as `re` does, and an index
  counts code points from the whole text's start.
- A text is held to `min_length` and `max_length`, in code points, before it is read: 128 at most
  unless the grammar sets another, and 1,024 at most whatever it sets. A scan is held to neither.
- `NumberParser(grammar, ...)` reads a text to an `int` of 64 bits (`parse_int64`) or of any size
  (`parse_int`), the nearest `float` of a binary64 or a binary32 (`parse_float`,
  `parse_float32`), a hexadecimal float to either (`parse_hex_float`, `parse_hex_float32`), and a
  `decimal.Decimal` with its digits as written (`parse_decimal`). Each has a `try_` read that
  answers `None` in place of a refusal. A float is rounded once from the exact value, ties to even,
  and may be an infinity or a zero.
- The parser's options, by keyword: `allow_integral_decimals`, which reads `1.0` and `1e3` as
  integers; `refuse_overflow`, which refuses a finite text that rounds to an infinity; and `min`,
  `exclusive_min`, `max`, `exclusive_max` and `multiple_of`, each an `int` or a `Decimal`, each
  judging the exact value the text writes.
- The lengths: `parse_int` holds `max_length` on its value's digits written out too.
  `parse_decimal` holds the power of ten of a value's leading digit to IEEE 754 decimal128's,
  -6,176 to 6,144, subnormals included, and reads a zero whatever its exponent, with its places
  held to 0 to 6,176.
- A refusal is a `NumberParserError`, a `ValueError`, of three kinds: a `NumberSyntaxError`, with a
  `reason`, `'CHARACTER'`, `'END'`, `'DECIMAL'` or `'SPECIAL_VALUE'`, and an `index`; a
  `NumberConstraintError`, with the `constraint` broken and the `bound` of a length, or `None`; and
  a `NumberLimitError`, with the `limit`, `'EXPONENT'` or `'RANGE'`, its `bound` and an `index`, or
  `None`. Their types are `Reason`, `Constraint` and `Limit`. A message holds nothing of the text.
- The forms, `IntegerForm`, `BasedIntegerForm`, `FloatForm`, `SpecialValueForm`, `RationalForm`
  and `ComplexForm`, hold each part as written, and read on to a value: `value`, `to_decimal`,
  `to_float`, `to_fraction`, a `fractions.Fraction`, and `to_complex`, a `Complex` of two
  decimals. `to_decimal` and `to_complex` refuse an exponent past decimal128's as `parse_decimal`
  does. `format_float` writes a `float` as a token the grammar reads.
- What surrounds a read does not change its answer: not the `decimal` context, nor
  `sys.set_int_max_str_digits`. On CPython 3.11.0 to 3.11.4, whose `re` has a fault in a possessive
  group, a text with a separator is read as on every other version.
