"""
The length of a text in UTF-8, in bytes, against a limit. A code point is one to four of them, and a
lone surrogate, which UTF-8 does not have, counts as three. Only a text that its ``len`` does not
settle is encoded, so nothing longer than the limit is.
"""

from __future__ import annotations


def is_longer_than(text: str, start: int, end: int, max_bytes: int) -> bool:
    """Whether ``text`` from ``start`` to ``end`` is more than ``max_bytes`` bytes of UTF-8."""
    length = end - start
    if length > max_bytes:
        return True
    if length * 4 <= max_bytes or text.isascii():
        return False
    return len(text[start:end].encode("utf-8", "surrogatepass")) > max_bytes


def is_shorter_than(text: str, start: int, end: int, min_bytes: int) -> bool:
    """Whether ``text`` from ``start`` to ``end`` is fewer than ``min_bytes`` bytes of UTF-8."""
    length = end - start
    if length >= min_bytes:
        return False
    if text.isascii():
        return True
    return len(text[start:end].encode("utf-8", "surrogatepass")) < min_bytes
