# trace: NFR-SC-04
"""Server-side input validation helpers shared by Web API and screens (NFR-SC-04, CMN-13, CMN-15, CMN-16).

Every check collects all failing items before raising, so that one response lists every invalid item (CMN-16).
"""

import re

from core.errors import ValidationFailed, detail

INT_PATTERN = re.compile(r"[+-]?[0-9]+")
ASCII_DIGITS = re.compile(r"[0-9]+")
MAX_DB_INTEGER = 2**63 - 1


def strip_text(value) -> str:
    """Remove leading/trailing whitespace (half/full width spaces, tabs, line breaks) (CMN-15)."""
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    return value.strip()


def is_blank(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def parse_int(value):
    """Return int for integers / integer strings, otherwise None (booleans, floats, other text are rejected)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if INT_PATTERN.fullmatch(text):
            digits = text.lstrip("+-").lstrip("0") or "0"
            if len(digits) > 30:  # avoid huge conversions; the value is an integer far outside every range
                return -(10**30) if text.startswith("-") else 10**30
            return int(text)
    return None


def parse_identifier(value):
    """Identifier used to designate an object (CMN-18): positive integer or None when not interpretable
    (values outside the database integer range are treated as not interpretable as well)."""
    number = parse_int(value)
    if number is None or number < 1 or number > MAX_DB_INTEGER:
        return None
    return number


def in_db_range(number: int) -> bool:
    return 1 <= number <= MAX_DB_INTEGER


class Errors:
    """Collects validation failures for all items and raises ValidationFailed once (CMN-16)."""

    def __init__(self):
        self.items: list = []

    def add(self, field_name: str, reason: str) -> None:
        self.items.append(detail(field_name, reason))

    def has(self, field_name: str) -> bool:
        return any(item["field"] == field_name for item in self.items)

    def __bool__(self) -> bool:
        return bool(self.items)

    def raise_if_any(self) -> None:
        if self.items:
            raise ValidationFailed(list(self.items))


def parse_page(value, errors: Errors, field_name: str = "page") -> int:
    """Page number: integer >= 1, default 1 when omitted (CMN-35)."""
    if is_blank(value):
        return 1
    number = parse_int(value)
    if number is None:
        errors.add(field_name, "ページ番号は1以上の整数で指定してください。")
        return 1
    if number < 1:
        errors.add(field_name, "ページ番号は1以上の整数で指定してください。")
        return 1
    return number
