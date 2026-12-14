# Changelog

What each version of `ltr8-number` changed. The versions are the project's, the same in every port.

## Unreleased

- Added: the library. `NumberGrammar` reads a number's text in full to its form, under RFC 8259's
  grammar or a wider one, and a rational and a complex number beside it. `NumberParser` reads one to
  an `int`, a `float` or a `decimal.Decimal`, and judges its exact value by bounds
  ([#29](https://github.com/ltr8-io/ltr8-number/issues/29)).
