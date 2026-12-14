"""The length of a range of a text in UTF-8, in bytes, against a limit."""

import itertools

from ltr8.number._utf8_length import is_longer_than, is_shorter_than

# The first and the last code point of each width, and surrogates, a high and a low one being two
# code points here, and six bytes.
WIDTHS = {
    0x0: 1,
    0x7F: 1,
    0x80: 2,
    0x7FF: 2,
    0x800: 3,
    0xFFFF: 3,
    0xD800: 3,
    0xDFFF: 3,
    0x10000: 4,
    0x10FFFF: 4,
}


def test_is_judged_in_bytes() -> None:
    # Every text of up to four of them, alone and in a larger one, against every limit about it.
    for size in range(5):
        for code_points in itertools.product(WIDTHS, repeat=size):
            text = "".join(map(chr, code_points))
            length = sum(WIDTHS[code_point] for code_point in code_points)
            larger = f"\U0001f600{text}\u00e9"
            for limit in range(18):
                longer, shorter = length > limit, length < limit
                assert is_longer_than(text, 0, size, limit) == longer, (code_points, limit)
                assert is_shorter_than(text, 0, size, limit) == shorter, (code_points, limit)
                assert is_longer_than(larger, 1, 1 + size, limit) == longer, (code_points, limit)
                assert is_shorter_than(larger, 1, 1 + size, limit) == shorter, (code_points, limit)
