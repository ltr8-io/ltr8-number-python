"""
What a host value holds, read by its class's own slots and methods, so that nothing of a
subclass's, no ``__getattribute__``, property or method, answers in its place.
"""

from decimal import Decimal
from fractions import Fraction

from ._kind import is_a

# ``Fraction`` keeps its terms in two slots, and its properties read them by an attribute lookup
# on the object, which a subclass may answer. The slots' own descriptors read the object.
_NUMERATOR = Fraction.__dict__["_numerator"]
_DENOMINATOR = Fraction.__dict__["_denominator"]

# The ``decimal`` built in C answers ``as_tuple`` from the object itself. The one written in Python,
# which a Python built with no ``_decimal`` has, reads ``self._sign``, ``self._int`` and
# ``self._exp`` by attribute lookup; its slots' own descriptors read the object.
_PURE = "_int" in Decimal.__dict__
if _PURE:
    _SIGN = Decimal.__dict__["_sign"]
    _INT = Decimal.__dict__["_int"]
    _EXP = Decimal.__dict__["_exp"]


def fraction_terms(value: Fraction) -> tuple[int, int]:
    """The two terms a ``Fraction`` holds, each a plain ``int``."""
    try:
        numerator: object = _NUMERATOR.__get__(value)
        denominator: object = _DENOMINATOR.__get__(value)
    except AttributeError:
        raise TypeError("the Fraction holds no terms") from None
    for term in (numerator, denominator):
        if not is_a(term, int) or is_a(term, bool):
            raise TypeError(f"the Fraction holds a term that is no int, but {type(term).__name__}")
    return int.__index__(numerator), int.__index__(denominator)  # type: ignore[arg-type]


def decimal_tuple(value: Decimal) -> tuple[int, tuple[int, ...], int | str]:
    """
    The sign, the digits and the exponent a ``Decimal`` holds, as ``Decimal.as_tuple`` gives them:
    the exponent is ``'n'``, ``'N'`` or ``'F'`` of a NaN, a signalling NaN or an infinity.
    """
    if not _PURE:
        sign, digits, exponent = Decimal.as_tuple(value)
        return sign, digits, exponent
    try:
        sign = _SIGN.__get__(value)
        held = _INT.__get__(value)
        exponent = _EXP.__get__(value)
    except AttributeError:
        raise TypeError("the Decimal holds no value") from None
    if (
        not is_a(sign, int)
        or not is_a(held, str)
        or not (is_a(exponent, int) or is_a(exponent, str))
    ):
        raise TypeError("the Decimal holds a part of another type")
    return (
        int.__index__(sign),
        tuple(map(int, str.__str__(held))),
        int.__index__(exponent) if is_a(exponent, int) else str.__str__(exponent),
    )
