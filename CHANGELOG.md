# Changelog

What each version of `ltr8-number` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

An exact decimal is bounded by IEEE 754 decimal128's exponents, not by its digits written out
(ltr8-io/ltr8-number#50). A caller that matches every kind of refusal adds an arm for the new one;
one that relied on `parse_decimal` refusing a value of many digits written out bounds the value
itself.

- Changed: the base of every refusal is `NumberParserError`, a `ValueError`, named after the parser
  that raises it, and no longer `NumberError`. It is a `NumberSyntaxError`, a
  `NumberConstraintError` or a `NumberLimitError`, and no other; a later version may add a kind, so
  a caller keeps a default arm
  ([ltr8-io/ltr8-number#59](https://github.com/ltr8-io/ltr8-number/issues/59)).
- Added: `NumberLimitError`, a refusal no option moves, with `limit`, a `Limit` (`'EXPONENT'` or
  `'RANGE'`), `bound`, an `int` on the side the value passed, and `index`, an `int` or `None`.
  `'RANGE'`, a value that an `int64` cannot hold, is no longer a `NumberSyntaxError`'s reason, and
  `'EXPONENT'` is no longer a constraint.
- Added: the constraint `'REFUSE_OVERFLOW'`. A text that rounds to an infinity under
  `refuse_overflow` is refused as that constraint, with no index, and no longer as the reason
  `'RANGE'`.
- Added: a `NumberConstraintError` carries `bound`, the figure a length was held to, for
  `'MIN_LENGTH'` and `'MAX_LENGTH'`, and `None` for every other constraint.
- Changed: the conformance suite is pinned to hub commit `520c164`. The reader maps the hub README's
  list of limits onto `NumberLimitError`.
- Added: the limit `'EXPONENT'`, in `Limit`, of a `NumberLimitError`. A `Decimal` read refuses a
  value that is not zero and whose leading digit's power of ten is outside -6,176 to 6,144,
  subnormals included, whatever the grammar's `max_length`. It is judged from the text's digits and
  exponent before the `Decimal` is made, after the length and before the bounds, so
  `1e1000000000` is refused as `1e6145` is.
- Changed: `parse_decimal`, `FloatForm.to_decimal` and `ComplexForm.to_complex` no longer hold
  `max_length` on the value's digits written out. `1e200`, `1e1024` and `1e-6176` are read under the
  default limit, and `1e6145` and `1e-6177` are refused as the limit `'EXPONENT'`. A zero is read
  whatever its exponent, with its places clamped to 0 to 6,176: `0e-9999` is `Decimal('0E-6176')`.
  `parse_int` keeps `max_length` on its digits written out, so `1e128` is still refused there.
- Removed: the attribute `max_length` of `FloatForm` and `ComplexForm`, which only the value's
  digits used. A form shows, compares and hashes by the parts written alone: `1e500` is one form
  under any limit.

- Changed: a text's length counts code points, as every port's does, where it counted the bytes of
  its UTF-8. `max_length` and `min_length` keep their figures, 128 by default and 1,024 at most, and
  their messages say "code points". A text of 100 two-byte characters, over the limit before, is
  within it now. A lone surrogate is one code point, and a high and a low one after it are two
  ([#41](https://github.com/ltr8-io/ltr8-number/issues/41)).
- Changed: a refusal holds nothing of the text. A `NumberSyntaxError` for `CHARACTER` no longer
  names the character: its message is `no number goes on at index 2`, where it was
  `no number goes on with 'x' at index 2`. No attribute, cause or context ever held the text
  ([#45](https://github.com/ltr8-io/ltr8-number/issues/45)).
- Changed: the message of a `SPECIAL_VALUE` and of a `RANGE` refusal states the index, as the others
  do: `the value at index 2 is outside the range of a signed integer of 64 bits`. The index was
  always in `error.index`.
- Added: the library. `NumberGrammar` reads a number's text in full to its form, under RFC 8259's
  grammar or a wider one, and a rational and a complex number beside it. `NumberParser` reads one to
  an `int`, a `float` or a `decimal.Decimal`, and judges its exact value by bounds
  ([#29](https://github.com/ltr8-io/ltr8-number/issues/29)).
- Fixed: on CPython 3.11.0 to 3.11.4, whose `re` has a fault in a possessive group, a text with a
  separator was read wrongly where separators are allowed. `1__` was refused at the wrong index, and
  `1_.5`, which is no number, was read: `parse_decimal("1_.5")` gave `Decimal('1.5')`,
  `is_valid("1_.5")` was true, and `parse_float("1_.5")` raised a bare `ValueError`. The grammar's
  separators are written so that no group fails at or after a repeat.
