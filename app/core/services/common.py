# trace: FR-010, FR-011, FR-021, FR-024, FR-030, FR-032, FR-040, FR-041, NFR-PF-08, NFR-SC-04
"""Shared helpers for the service layer: time, text, numbers, paging, ordering.

Every external input is validated on the server regardless of what the screen
sent (CMN-13, NFR-SC-04).
"""

import math
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db import connection
from django.db.models.functions import Collate
from django.utils import timezone

# Whitespace removed from text input before judging and storing (CMN-15).
TRIM_CHARS = " \t\r\n\v\f\u3000"

# Only half width ASCII digits are accepted as numbers. CMN-15 forbids
# converting between full width and half width characters, so full width
# digits (U+FF10..U+FF19), other Unicode decimal digits (e.g. U+0663) and
# digit-like characters that int() rejects (e.g. U+00B2) are all treated as
# "not an integer" and reported as an input error (ERR-01), never as a system
# error (ERR-08).
ASCII_DIGITS = re.compile(r"^[0-9]+$")

# Upper bound on the number of significant digits accepted from an external
# input. Every identifier and amount of this system is held in a 64 bit
# integer column, whose widest value has 19 digits, so a longer value cannot
# denote any stored row or any valid amount. The bound also keeps the parsing
# away from CPython's 4300 digit limit for int()/str() conversion, which would
# otherwise raise ValueError and turn an oversized input into a system error
# (ERR-08) instead of an input error (ERR-01).
MAX_NUMERIC_DIGITS = 19


# trace: FR-030
def now() -> datetime:
    """Current time, truncated to seconds (CMN-29, DCN-12)."""
    return timezone.localtime(timezone.now()).replace(microsecond=0)


# trace: FR-024, FR-041
def to_iso(value) -> str | None:
    """ISO 8601 with the +09:00 offset (Project AI Steering 6), or None."""
    if value is None:
        return None
    return timezone.localtime(value).isoformat()


# trace: FR-011
def trim(value: Any) -> str:
    """Strip leading/trailing whitespace (half width, full width, tab, newline)."""
    if value is None:
        return ""
    return str(value).strip(TRIM_CHARS)


# trace: FR-011, FR-021, FR-030, FR-041, NFR-SC-04
def is_ascii_digits(text: str) -> bool:
    """True when ``text`` is an acceptable integer literal (CMN-15).

    The single judgement point for "is this an integer?" used by every caller
    (query parameters, request bodies, the definition file of FR-060 and the
    regular expressions that judge numeric formats). Half width ASCII digits
    only, and at most ``MAX_NUMERIC_DIGITS`` significant digits; leading zeros
    are not counted. Anything else is "not an integer" and is reported by the
    caller as an input error (ERR-01) or as 対象なし for an identifier
    (CMN-18) - never as a system error (ERR-08).
    """
    if not text or ASCII_DIGITS.match(text) is None:
        return False
    return len(text.lstrip("0")) <= MAX_NUMERIC_DIGITS


# trace: FR-011, FR-021, FR-030, FR-041, NFR-SC-04
def in_numeric_range(value: int) -> bool:
    """True when an already parsed integer is within the accepted width.

    A JSON request body can carry an integer literal directly, so the same
    bound as :func:`is_ascii_digits` is applied to that path.
    """
    return abs(value) < 10**MAX_NUMERIC_DIGITS


# trace: FR-011, FR-032, FR-040, FR-041
def parse_page(value: Any) -> int | None:
    """Page number: integer >= 1, default 1. ``None`` means invalid (CMN-35)."""
    if value is None or value == "":
        return 1
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        if not in_numeric_range(value):
            return None
        page = value
    else:
        text = trim(value)
        if not is_ascii_digits(text):
            return None
        page = int(text)
    return page if page >= 1 else None


# trace: FR-021
def parse_int(value: Any) -> int | None:
    """Parse an integer input value; ``None`` when it is not an integer."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if in_numeric_range(value) else None
    text = trim(value)
    if text.startswith("-"):
        body, sign = text[1:], -1
    else:
        body, sign = text, 1
    if not is_ascii_digits(body):
        return None
    return sign * int(body)


# trace: FR-011, FR-032, FR-040, FR-041, NFR-PF-08
@dataclass(frozen=True)
class Page:
    """One page of a list response (NFR-PF-08)."""

    results: list[Any]
    page: int
    page_size: int
    total_count: int
    total_pages: int


# trace: FR-011, FR-032, FR-040, FR-041, NFR-PF-08
def paginate(queryset, page: int, page_size: int) -> Page:
    """Slice ``queryset``; a page beyond the last one returns an empty list."""
    total_count = queryset.count()
    total_pages = math.ceil(total_count / page_size) if total_count else 0
    if page > total_pages:
        results: list[Any] = []
    else:
        start = (page - 1) * page_size
        results = list(queryset[start : start + page_size])
    return Page(
        results=results,
        page=page,
        page_size=page_size,
        total_count=total_count,
        total_pages=total_pages,
    )


# trace: FR-010, FR-011, FR-040
def codepoint(field: str):
    """Order a text column by Unicode code point (CMN-36).

    PostgreSQL uses the database collation by default, so the "C" collation is
    requested explicitly; other backends already compare by code point.
    """
    if connection.vendor == "postgresql":
        return Collate(field, "C")
    return field
