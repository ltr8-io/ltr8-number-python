"""
Reads a number's text in full, against a grammar the caller sets, and gives its form as written and
its exact value.

``NumberGrammar`` says what texts are numbers: with no option, exactly the ``number`` of RFC 8259,
JSON's. It reads a text to a form, which holds each part as written. ``NumberParser`` reads one to
an ``int``, a ``float`` or a ``decimal.Decimal``, and judges its exact value by bounds.

A refusal is a ``NumberParserError``, which is a ``ValueError``: a ``NumberSyntaxError`` with a
reason and an index, a ``NumberConstraintError`` that names the option broken, or a
``NumberLimitError`` for a value past a limit that no option moves, with the limit, its ``bound``
and an index. Beside each read is one whose name begins ``try_``, which answers None in place of a
refusal.

**A text is bounded before it is read.** One longer than 128 code points is refused, or than the
``max_length`` a grammar is given, 1,024 at most. An ``int`` whose exponent gives it more digits
than that, written out, is refused before it is built. A ``Decimal`` is bounded by its exponent
instead: the power of ten of its leading digit is from -6,176 to 6,144, decimal128's, or it is
refused as the limit ``EXPONENT``.

**What surrounds a read does not change its answer**: not the precision or the traps of the
``decimal`` context, nor ``sys.set_int_max_str_digits``.
"""

from __future__ import annotations

from ._errors import (
    Constraint,
    Limit,
    NumberConstraintError,
    NumberLimitError,
    NumberParserError,
    NumberSyntaxError,
    Reason,
)
from ._format import format_float
from ._forms import (
    BasedIntegerForm,
    Complex,
    ComplexForm,
    FloatForm,
    IntegerForm,
    NumberForm,
    Radix,
    RationalForm,
    Sign,
    SpecialValueForm,
)
from ._grammar import NumberGrammar
from ._parser import NumberParser

__all__ = [
    "BasedIntegerForm",
    "Complex",
    "ComplexForm",
    "Constraint",
    "FloatForm",
    "IntegerForm",
    "Limit",
    "NumberConstraintError",
    "NumberForm",
    "NumberGrammar",
    "NumberLimitError",
    "NumberParser",
    "NumberParserError",
    "NumberSyntaxError",
    "Radix",
    "RationalForm",
    "Reason",
    "Sign",
    "SpecialValueForm",
    "format_float",
]

# Shown, and pickled, by the name a caller imports it by. What reads the hints of a class then looks
# for their names here too. So the modules that define these write a hint as a type and not as its
# name, which is to have no ``from __future__ import annotations``.
for _public in (
    BasedIntegerForm,
    Complex,
    ComplexForm,
    FloatForm,
    IntegerForm,
    NumberConstraintError,
    NumberLimitError,
    NumberParserError,
    NumberGrammar,
    NumberParser,
    NumberSyntaxError,
    RationalForm,
    SpecialValueForm,
    format_float,
):
    _public.__module__ = __name__
del _public
