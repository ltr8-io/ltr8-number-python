# Changelog

What each version of `ltr8-number` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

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
