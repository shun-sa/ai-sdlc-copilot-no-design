# trace: NFR-SC-04
"""Input normalisation helpers shared by every feature (CMN-13, CMN-15).
"""
from __future__ import annotations

import re

# CMN-15: half-width space, full-width space, tab and line breaks are
# trimmed.
WHITESPACE = " \u3000\t\r\n"
_INT_RE = re.compile(r"([+-]?)([0-9]+)")
# NFR-SC-04 (桁数): integers are read exactly up to MAX_INT_DIGITS
# significant digits. A longer digit string is still an integer, but its
# exact value is never built: it is read as the "sufficiently large"
# value +/-INT_SATURATION, which is far above every value range of the
# system (identifiers are 64-bit, quantities 1..10, page numbers) and
# far below Python's int/str conversion limit. The usual rules therefore
# apply unchanged: an identifier is "not found" (CMN-18), a page number
# is beyond the last page (empty list, CMN-35), a quantity exceeds the
# limit (E-021-05 / E-022-05) and a negative value is below the minimum.
# No huge value reaches the DB.
MAX_INT_DIGITS = 100
INT_SATURATION = 10 ** MAX_INT_DIGITS


def strip_ws(value: str) -> str:
    return value.strip(WHITESPACE)


def text_or_none(value) -> str | None:
    """Trimmed string, or None when the value is missing or not a
    string.
    """
    if value is None or not isinstance(value, str):
        return None
    return strip_ws(value)


def int_from_digits(sign: str, digits: str) -> int:
    """Integer for a sign ("", "+" or "-") and ASCII digits; beyond
    MAX_INT_DIGITS it saturates to +/-INT_SATURATION.
    """
    significant = digits.lstrip("0") or "0"
    if len(significant) > MAX_INT_DIGITS:
        return -INT_SATURATION if sign == "-" else INT_SATURATION
    return int(sign + significant)


def int_from_json_literal(literal: str) -> int:
    """`parse_int` hook for json.loads: JSON integer literals (-?digits)
    follow the same digit rule (no huge values).
    """
    if literal.startswith("-"):
        return int_from_digits("-", literal[1:])
    return int_from_digits("", literal)


def parse_int(value) -> int | None:
    """Integer value or None. Booleans, floats and non-digit strings are
    not integers (over-long ones saturate).
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return max(-INT_SATURATION, min(value, INT_SATURATION))
    if isinstance(value, str):
        match = _INT_RE.fullmatch(strip_ws(value))
        if match is None:
            return None
        return int_from_digits(*match.groups())
    return None


def parse_id(value) -> int | None:
    """Identifier given in a URL or form. Values that cannot be read as
    a positive integer are None (CMN-18).
    """
    number = parse_int(value)
    if number is None or number < 1 or number > 9_223_372_036_854_775_807:
        return None
    return number
