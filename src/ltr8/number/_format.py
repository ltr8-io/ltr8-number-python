"""The text of a float."""

from __future__ import annotations

import math


def format_float(value: float, /) -> str:
    """
    ``value`` as a text that reads back to it. A finite one is written as ``repr`` writes it, which
    is a number of RFC 8259. A NaN is ``.nan``, and an infinity ``+.inf`` or ``-.inf``, which a
    grammar of ``allow_special_values`` and ``allow_plus_sign`` reads.

    Raises:
        TypeError: if ``value`` is not a ``float``. An ``int`` is no float, and may be near none.
    """
    if not isinstance(value, float):
        raise TypeError(f"the value must be a float, not {type(value).__name__}")
    if math.isnan(value):
        return ".nan"
    if math.isinf(value):
        return "+.inf" if value > 0 else "-.inf"
    # A subclass, as NumPy's is, may have a repr of its own.
    return float.__repr__(value)
