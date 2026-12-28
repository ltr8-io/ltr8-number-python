"""What surrounds a read changes no answer: the hub's suite, run through the shared reader, passes
under a ``decimal`` context that traps every signal and holds one digit, and under the least
``sys.set_int_max_str_digits``."""

import decimal
import sys

from tests.hub.suite import open_hub, run
from tests.hub_adapter import ADAPTER

SIGNALS = [
    decimal.Clamped,
    decimal.DivisionByZero,
    decimal.Inexact,
    decimal.InvalidOperation,
    decimal.Overflow,
    decimal.Rounded,
    decimal.Subnormal,
    decimal.Underflow,
    decimal.FloatOperation,
]


def test_answers_alike_whatever_surrounds_it() -> None:
    # Every signal of ``decimal`` raises, and its context holds one digit and no exponent.
    context = decimal.Context(
        prec=1, rounding=decimal.ROUND_UP, Emin=0, Emax=0, capitals=0, clamp=1, traps=SIGNALS
    )
    digits = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(sys.int_info.str_digits_check_threshold)
    try:
        with decimal.localcontext(context):
            result = run(open_hub(ADAPTER))
    finally:
        sys.set_int_max_str_digits(digits)
    assert result.ok, result.text()
