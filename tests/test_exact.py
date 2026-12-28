"""Exact arithmetic, held to ``Fraction``, and its rounding, held to the host's where it has one."""

import random
import struct
from decimal import Decimal
from fractions import Fraction

from ltr8.number import FloatFormat
from ltr8.number._exact import (
    Exact,
    compare,
    is_multiple,
    nearest_float,
    of_binary,
    of_decimal,
    quotient,
)

WIDE = FloatFormat(allow_special_values=True, allow_separators=True, max_length=1_024)
WIDE32 = FloatFormat(
    width="binary32", allow_special_values=True, allow_separators=True, max_length=1_024
)


def _fraction(value: Exact) -> Fraction:
    number, twos, fives = value
    return number * Fraction(2) ** twos * Fraction(5) ** fives


def _values(seed: int, count: int) -> list[Exact]:
    chosen = random.Random(seed)
    values: list[Exact] = [(0, 0, 0), (0, 7, 7), (0, -7, 0), (1, 0, 0), (-1, 0, 0)]
    for _ in range(count):
        number = chosen.randint(-40, 40) * 10 ** chosen.randint(0, 3)
        power = chosen.randint(-5, 5)
        values.append((number, power, chosen.choice([power, 0])))
    return values


def test_compares_and_divides_as_fractions_do() -> None:
    values = _values(1, 250)
    for left in values:
        for right in values:
            first, second = _fraction(left), _fraction(right)
            assert compare(left, right) == (first > second) - (first < second), (left, right)
            if right[0] > 0:
                assert is_multiple(left, right) == ((first / second).denominator == 1)
                assert Fraction(*quotient(left, right)) == first / second


def test_holds_an_exponent_past_every_bound_as_one_at_the_end() -> None:
    # The greatest and the least a bound may be, and the steps with the most powers of two and five.
    greatest = of_decimal(10**1_024 - 1, 8_192)
    least = of_decimal(1, -8_192)
    steps = [of_decimal(2**3_401, 8_192), of_decimal(5**1_465, 8_192), greatest, least]
    digits = 10**1_023
    for far in (12_001, 10**50, 10**1_000):
        assert compare(of_decimal(1, far), greatest) > 0
        assert compare(of_decimal(-1, far), of_decimal(-(10**1_024) + 1, 8_192)) < 0
        assert compare(of_binary(1, 3 * far), greatest) > 0
        assert compare(of_decimal(digits, -far), least) < 0
        assert compare(of_decimal(digits, -far), (0, 0, 0)) > 0
        assert compare(of_binary(16**1_024 - 1, -3 * far), least) < 0
        assert [is_multiple(of_decimal(1, far), step) for step in steps] == [
            True,
            True,
            False,
            True,
        ]
        assert not any(is_multiple(of_decimal(digits, -far), step) for step in steps)
        assert not any(is_multiple(of_binary(2**4_095, -3 * far), step) for step in steps)
        # A third of a power of ten is no integer, and three times one is a multiple of three.
        assert not is_multiple(of_decimal(1, far), (3, 0, 0))
        assert is_multiple(of_decimal(3, far), (3, 0, 0))
        assert is_multiple(of_binary(1, 3 * far), of_binary(1, 4_000))


def _decimal_texts(seed: int, count: int, exponents: tuple[int, int]) -> list[str]:
    chosen = random.Random(seed)
    texts = []
    for _ in range(count):
        digits = str(chosen.getrandbits(chosen.choice([8, 24, 53, 54, 64, 200])))
        texts.append(f"{digits}.{chosen.getrandbits(30)}e{chosen.randint(*exponents)}")
    return texts


def test_rounds_to_a_binary64_as_the_host_does() -> None:
    for text in _decimal_texts(2, 4_000, (-345, 310)):
        exact = Fraction(text)
        unscaled, scale = Decimal(text).as_tuple()[1:]
        assert isinstance(scale, int)
        value = of_decimal(int("".join(map(str, unscaled))), scale)
        assert nearest_float(value, 53, -1_074, 1_024) == float(text), text
        assert _fraction(value) == exact
    chosen = random.Random(3)
    for _ in range(4_000):
        digits = f"{chosen.getrandbits(chosen.choice([8, 53, 54, 55, 120])):x}"
        text = f"0x{digits}.{chosen.getrandbits(20):x}p{chosen.randint(-1_200, 1_030)}"
        try:
            host: float | None = float.fromhex(text)
        except OverflowError:
            # A hexadecimal float that rounds to an infinity is refused, REFUSE_OVERFLOW.
            host = None
        assert WIDE.try_read_hex_float(text) == host, text


def _binary32(bits: int) -> Fraction:
    (value,) = struct.unpack(">f", bits.to_bytes(4, "big"))
    return Fraction(value)


def test_rounds_to_a_binary32_once() -> None:
    chosen = random.Random(4)
    for _ in range(1_500):
        # A value, the one after it, and the point halfway between, which goes to the even one.
        bits = chosen.choice([chosen.randrange(1 << 23), chosen.randrange(0x7F7FFFFF)])
        below, above = _binary32(bits), _binary32(bits + 1)
        even = below if bits % 2 == 0 else above
        halfway = (below + above) / 2
        for twist, expected in ((-1, below), (0, even), (1, above)):
            # Far nearer the halfway point than any binary64 but the point itself.
            number = halfway * 2**400 + twist
            assert number.denominator == 1
            text = f"0x{number.numerator:x}p-400"
            assert Fraction(WIDE32.read_hex_float(text)) == expected, (bits, twist)
            unscaled = number.numerator * 5**400
            value = (unscaled, -400, -400)
            assert Fraction(nearest_float(value, 24, -149, 128)) == expected, (bits, twist)


def test_rounds_a_binary32_where_two_roundings_give_another() -> None:
    fmt = FloatFormat(width="binary32")
    text = "1.0000000596046447753906251"
    (twice,) = struct.unpack("f", struct.pack("f", float(text)))
    assert twice == 1.0
    assert fmt.read(text) == 1.0 + 2**-23
    assert fmt.read_hex_float("0x1.000001000000001p0") == 1.0 + 2**-23
