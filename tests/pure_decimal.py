"""
Runs the tests with ``decimal`` in Python: ``python tests/pure_decimal.py``.

A Python that is built without the library ``_decimal`` is written for has no other, and some that
are released are built so. It is slower, and it reads and writes digits by ``int`` and ``str``, with
the limit that a process puts on those.
"""

import sys

if "decimal" in sys.modules:
    raise AssertionError("decimal is imported already")
sys.modules["_decimal"] = None  # type: ignore[assignment]

import decimal  # noqa: E402

import pytest  # noqa: E402

if decimal.Decimal.__module__ != "decimal" or not hasattr(decimal.Decimal, "_fix"):
    raise AssertionError("decimal is not the one in Python")
sys.exit(pytest.main(sys.argv[1:]))
