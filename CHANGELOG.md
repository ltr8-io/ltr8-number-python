# Changelog

What each version of `ltr8-number` changed. The versions are the project's, the same in every port.

## Unreleased

- Added: the library. `NumberGrammar` reads a number's text in full to its form, under RFC 8259's
  grammar or a wider one, and a rational and a complex number beside it. `NumberParser` reads one to
  an `int`, a `float` or a `decimal.Decimal`, and judges its exact value by bounds
  ([#29](https://github.com/ltr8-io/ltr8-number/issues/29)).
- Fixed: on CPython 3.11.0 to 3.11.4, whose `re` has a fault in a possessive group, a text with a
  separator was read wrongly where separators are allowed. `1__` was refused at the wrong index, and
  `1_.5`, which is no number, was read: `parse_decimal("1_.5")` gave `Decimal('1.5')`,
  `is_valid("1_.5")` was true, and `parse_float("1_.5")` raised a bare `ValueError`. The grammar's
  separators are written so that no group fails at or after a repeat.
