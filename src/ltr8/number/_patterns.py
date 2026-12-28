"""
The grammar of each format, as regular expressions over ASCII.

A format has two. ``whole`` matches a text of the format. ``opening`` matches the longest prefix of
any text that some text of the format begins with, and where it ends is a refusal's index. The next
character settles every choice in them, and a run of digits is possessive, so ``re`` never goes
back over one. Were it not, ``re`` would hold over 60 bytes for each separator in the run, and a
scan has no limit on a text's length.

The bounds on digits are no part of these: they are judged over what ``opening`` matches.
"""

from __future__ import annotations

import re
from functools import cache
from typing import NamedTuple


class Switches(NamedTuple):
    """The seven switches of a grammar, in the order of ``NumberGrammar``'s options."""

    plus_sign: bool
    leading_point: bool
    separators: bool
    radix_prefixes: bool
    special_values: bool
    leading_zeros: bool = False
    refuse_exponent: bool = False


class Format(NamedTuple):
    whole: re.Pattern[str]
    opening: re.Pattern[str]


_DIGIT = "[0-9]"
_HEX = "[0-9a-fA-F]"
_NOTHING = "(?!)"


class _Pieces:
    """
    What the formats share. A piece named ``opening_`` matches what some text of that piece begins
    with. In one, what comes after a run of digits looks behind for a digit, since a run that ends
    in a separator goes on with nothing else.
    """

    def __init__(self, switches: Switches) -> None:
        # Nothing in the body of a possessive group may fail at or after a repeat: in a fault of
        # CPython 3.11.0 to 3.11.4 the group does not go back, and ``1__`` is refused at the wrong
        # index and ``1_.5`` is read. Here the body fails at the digit that follows ``_``, before
        # its repeat. A look-ahead that holds a repeat fails in the same way.
        self._more = "(?:_{0}{0}*+)*+" if switches.separators else ""
        self._separator = "_?" if switches.separators else ""
        self.sign = "[-+]" if switches.plus_sign else "-"
        self.digits = self.run(_DIGIT)
        if switches.leading_zeros:
            # Any run of digits, read in decimal.
            self.natural = f"(?:{self.digits})"
            opening_natural = self.opening_run(_DIGIT)
        else:
            self.natural = f"(?:0|{self.run(_DIGIT, first='[1-9]')})"
            opening_natural = f"0|{self.opening_run(_DIGIT, first='[1-9]')}"
        self.magnitude = rf"{self.natural}(?:\.{self.digits})?"
        opening_fraction = rf"\.(?:{self.opening_run(_DIGIT)})?"
        leading = ""
        if switches.leading_point:
            self.magnitude = rf"(?:{self.magnitude}|\.{self.digits})"
            leading = f"|{opening_fraction}"
        self.exponent = ""
        opening_exponent = ""
        if not switches.refuse_exponent:
            self.exponent = f"(?:[eE][-+]?{self.digits})?"
            opening_exponent = f"(?:(?<={_DIGIT})[eE][-+]?(?:{self.opening_run(_DIGIT)})?)?"
        self.magnitude += self.exponent
        self.opening_natural = f"(?:{opening_natural})"
        self.opening_magnitude = (
            f"(?:(?:{opening_natural})(?:(?<={_DIGIT}){opening_fraction})?{leading})"
            f"{opening_exponent}"
        )

    def run(self, digit: str, first: str | None = None) -> str:
        """Digits, each ``digit`` but perhaps the first, with a separator where one may stand."""
        return f"{first or digit}{digit}*+{self._more.format(digit)}"

    def opening_run(self, digit: str, first: str | None = None) -> str:
        return self.run(digit, first) + self._separator


@cache
def number_format(switches: Switches) -> Format:
    """
    ``number``. Its groups are the same under every switch, and one of a form that the switches
    leave out matches nothing: ``sign``, ``integer``, ``fraction``, ``exponent_sign``, ``exponent``,
    ``hexadecimal``, ``octal``, ``binary``, ``infinity`` and ``nan``.
    """
    pieces = _Pieces(switches)
    prefixes = {"hexadecimal": ("0x", _HEX), "octal": ("0o", "[0-7]"), "binary": ("0b", "[01]")}
    based = [
        f"{prefix}(?P<{name}>{pieces.run(digit)})"
        if switches.radix_prefixes
        else f"(?P<{name}>{_NOTHING})"
        for name, (prefix, digit) in prefixes.items()
    ]
    opening = [
        f"{prefix}(?:{pieces.opening_run(digit)})?"
        for prefix, digit in prefixes.values()
        if switches.radix_prefixes
    ]
    infinity = nan = _NOTHING
    opening_nan = ""
    if switches.special_values:
        infinity, nan = r"\.inf(?:inity)?", r"\.nan"
        opening += [_opening_word(".infinity")]
        opening_nan = f"{_opening_word('.nan')}|"
    opening.append(pieces.opening_magnitude)
    if switches.special_values:
        opening.append(r"\.")

    integer = f"(?P<integer>{pieces.natural})"
    if switches.leading_point:
        integer = rf"(?=\.?{_DIGIT}){integer}?"
    exponent = f"(?P<exponent>{_NOTHING})?(?P<exponent_sign>{_NOTHING})?"
    if not switches.refuse_exponent:
        exponent = f"(?:[eE](?P<exponent_sign>[-+])?(?P<exponent>{pieces.digits}))?"
    whole = (
        f"(?P<sign>{pieces.sign})?(?:"
        rf"{integer}(?:\.(?P<fraction>{pieces.digits}))?{exponent}"
        f"|{'|'.join(based)}|(?P<infinity>{infinity}))|(?P<nan>{nan})"
    )
    return Format(
        re.compile(whole),
        re.compile(f"{opening_nan}(?:{pieces.sign})?(?:{'|'.join(opening)})?"),
    )


def _opening_word(word: str) -> str:
    """The prefixes of ``word`` of two characters or more, the longest first."""
    return "|".join(re.escape(word[:length]) for length in range(len(word), 1, -1))


@cache
def special_value(plus_sign: bool) -> re.Pattern[str]:
    """
    A special value whole, as ``number`` reads one with ``allow_special_values``: its groups are
    ``nan`` and ``infinity``.
    """
    sign = "[-+]" if plus_sign else "-"
    return re.compile(rf"(?P<nan>\.nan)|{sign}?(?P<infinity>\.inf(?:inity)?)")


@cache
def rational_format(switches: Switches) -> Format:
    """
    ``rational``, whose groups are ``sign``, ``numerator`` and ``denominator``. With leading zeros
    the denominator is any run of digits, and one of zeros alone is refused by the grammar's reader.
    """
    pieces = _Pieces(switches)
    if switches.leading_zeros:
        denominator = pieces.digits
        opening_denominator = pieces.opening_run(_DIGIT)
    else:
        denominator = pieces.run(_DIGIT, first="[1-9]")
        opening_denominator = pieces.opening_run(_DIGIT, first="[1-9]")
    whole = (
        f"(?P<sign>{pieces.sign})?(?P<numerator>{pieces.natural})/(?P<denominator>{denominator})"
    )
    opening = (
        f"(?:{pieces.sign})?(?:{pieces.opening_natural}"
        f"(?:(?<={_DIGIT})/(?:{opening_denominator})?)?)?"
    )
    return Format(re.compile(whole), re.compile(opening))


@cache
def complex_format(switches: Switches) -> Format:
    """
    ``complex``, whose groups are ``sign`` and ``first``; ``second_sign`` and ``second`` where it
    has two parts; and ``unit`` where it is an imaginary part alone. A real part alone has neither.
    """
    pieces = _Pieces(switches)
    whole = (
        f"(?P<sign>{pieces.sign})?(?P<first>{pieces.magnitude})"
        f"(?:(?P<second_sign>[-+])(?P<second>{pieces.magnitude})[ij]|(?P<unit>[ij]))?"
    )
    opening = (
        f"(?:{pieces.sign})?(?:{pieces.opening_magnitude}"
        f"(?:(?<={_DIGIT})(?:[ij]|[-+](?:{pieces.opening_magnitude}(?:(?<={_DIGIT})[ij])?)?))?)?"
    )
    return Format(re.compile(whole), re.compile(opening))


@cache
def hex_float_format(switches: Switches) -> Format:
    """
    ``hex-float``, whose groups are ``sign``, ``integer``, ``fraction``, ``exponent_sign`` and
    ``exponent``. Neither leading zeros nor ``refuse_exponent`` changes it: its digits took leading
    zeros already, and its binary exponent is no decimal one.
    """
    pieces = _Pieces(switches._replace(leading_zeros=False, refuse_exponent=False))
    whole = (
        rf"(?P<sign>{pieces.sign})?0x(?=\.?{_HEX})(?P<integer>{pieces.run(_HEX)})?"
        rf"(?:\.(?P<fraction>{pieces.run(_HEX)}))?"
        f"[pP](?P<exponent_sign>[-+])?(?P<exponent>{pieces.digits})"
    )
    opening_fraction = rf"\.(?:{pieces.opening_run(_HEX)})?"
    opening = (
        f"(?:{pieces.sign})?(?:0(?:x(?:"
        f"(?:{pieces.opening_run(_HEX)}(?:(?<={_HEX}){opening_fraction})?|{opening_fraction})"
        f"(?:(?<={_HEX})[pP][-+]?(?:{pieces.opening_run(_DIGIT)})?)?)?)?)?"
    )
    return Format(re.compile(whole), re.compile(opening))
