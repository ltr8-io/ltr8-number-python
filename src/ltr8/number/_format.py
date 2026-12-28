"""The text of a float."""

import math

from ._kind import is_a


def format_float(value: float, /) -> str:
    """
    ``value`` as a text that reads back to it. A finite one is written as ``repr`` writes it, which
    is a number of RFC 8259. A NaN is ``.nan``, and an infinity ``.inf`` or ``-.inf``, which a
    grammar of ``allow_special_values`` reads under any other switch.

    Raises:
        TypeError: if ``value`` is not a ``float``. An ``int`` is no float, and may be near none.
    """
    if not is_a(value, float):
        raise TypeError(f"the value must be a float, not {type(value).__name__}")
    # The float's own value: a subclass, as NumPy's is, may have a repr and comparisons of its own.
    plain = float.__float__(value)
    if math.isnan(plain):
        return ".nan"
    if math.isinf(plain):
        return ".inf" if plain > 0 else "-.inf"
    return float.__repr__(plain)
