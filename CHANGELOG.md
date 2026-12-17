# Changelog

What each version of `ltr8-number` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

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
