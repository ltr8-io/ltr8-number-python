"""
Reads a number's text in full, against a grammar the caller sets, and gives its form as written and
its exact value; and writes a value back as a text the same format reads.

``NumberGrammar`` says what texts are numbers: with no option, exactly the ``number`` of RFC 8259,
JSON's. It reads a text to a form, which holds each part as written. A format reads a text to a
value of Python's own and writes one back, under one set of options: ``IntegerFormat`` to an
``int``, ``DecimalFormat`` to a ``decimal.Decimal``, ``FloatFormat`` to a ``float``,
``RationalFormat`` to a ``fractions.Fraction`` and ``ComplexFormat`` to a ``Complex`` of two exact
parts. ``DecimalWriter`` writes a ``Decimal`` as plain text to a number of places.

A refusal of a read is a ``NumberParserError``, which is a ``ValueError``: a ``NumberSyntaxError``
with a reason and an index, a ``NumberConstraintError`` that names the option broken, or a
``NumberLimitError`` for a value past a limit that no option moves, with the limit, its ``bound``
and an index. A write is refused with the refusal its read would give the text it would write, and
a ``float`` that no binary32 holds, written by a format of that width, with a ``NumberTextError``.
A caller may give a format refusals of its own. Beside each read is one whose name begins
``try_``, which answers None in place of a refusal.

**A text is bounded before it is read.** One longer than 128 code points is refused, or than the
``max_length`` a grammar is given, 1,024 at most. An ``int`` whose exponent gives it more digits
than that, written out, is refused before it is built. A ``Decimal`` is bounded by its exponent
instead: the power of ten of its leading digit is from -6,176 to 6,144, decimal128's, or it is
refused as the limit ``EXPONENT``.

**What surrounds a read does not change its answer**: not the precision or the traps of the
``decimal`` context, nor ``sys.set_int_max_str_digits``.
"""

from ._base import LibraryReadRefusal, LibraryWriteRefusal
from ._bounds import IntegerSize
from ._complex_format import ComplexFormat
from ._decimal_format import DecimalFormat
from ._errors import (
    Constraint,
    Limit,
    NumberConstraintError,
    NumberLimitError,
    NumberParserError,
    NumberSyntaxError,
    NumberTextError,
    Reason,
    TextReason,
)
from ._float_format import FloatFormat, Width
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
from ._integer_format import IntegerFormat
from ._rational_format import RationalFormat
from ._writer import DecimalWriter, Rounding

__all__ = [
    "BasedIntegerForm",
    "Complex",
    "ComplexForm",
    "ComplexFormat",
    "Constraint",
    "DecimalFormat",
    "DecimalWriter",
    "FloatForm",
    "FloatFormat",
    "IntegerForm",
    "IntegerFormat",
    "IntegerSize",
    "Limit",
    "NumberConstraintError",
    "NumberForm",
    "NumberGrammar",
    "NumberLimitError",
    "NumberParserError",
    "NumberSyntaxError",
    "NumberTextError",
    "Radix",
    "RationalForm",
    "RationalFormat",
    "Reason",
    "Rounding",
    "Sign",
    "SpecialValueForm",
    "TextReason",
    "Width",
    "format_float",
]

_FORMATS = (IntegerFormat, DecimalFormat, FloatFormat, RationalFormat, ComplexFormat)
for _format in _FORMATS:
    _name = _format.__name__
    _format._DEFAULT_READ = LibraryReadRefusal(_name)
    _format._DEFAULT_WRITE = LibraryWriteRefusal(_name)
    _format.DEFAULT_READ_REFUSAL = _format._DEFAULT_READ
    _format.DEFAULT_WRITE_REFUSAL = _format._DEFAULT_WRITE
    _format.STANDARD = _format()
del _name

# Shown, and pickled, by the name a caller imports it by. What reads the hints of a class then looks
# for their names here too. So the modules that define these write a hint as a type and not as its
# name, which is to have no ``from __future__ import annotations``.
for _public in (
    BasedIntegerForm,
    Complex,
    ComplexForm,
    ComplexFormat,
    DecimalFormat,
    DecimalWriter,
    FloatForm,
    FloatFormat,
    IntegerForm,
    IntegerFormat,
    IntegerSize,
    NumberConstraintError,
    NumberLimitError,
    NumberParserError,
    NumberGrammar,
    NumberSyntaxError,
    NumberTextError,
    RationalForm,
    RationalFormat,
    SpecialValueForm,
    format_float,
):
    _public.__module__ = __name__
for _format in _FORMATS:
    _format.ReadRefusal.__module__ = __name__
    _format.WriteRefusal.__module__ = __name__
del _public, _format
