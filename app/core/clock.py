# trace: NFR-EN-04, NFR-OM-06
"""Single source of "now" for business decisions (CMN-29: JST, judged in
whole seconds).

When test hooks are enabled in a non-production environment the current
time can be fixed to an arbitrary instant (NFR-OM-06 (1)). In production
the fixed clock can never be set.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from django.utils import timezone

JST = ZoneInfo("Asia/Tokyo")


# trace: NFR-EN-04, NFR-OM-06
def now_precise() -> datetime:
    from core import testhooks

    fixed = testhooks.fixed_now()
    if fixed is not None:
        return fixed
    return timezone.now().astimezone(JST)


# trace: NFR-EN-04
def now() -> datetime:
    """Processing time truncated to the second (milliseconds and below
    are cut off).
    """
    return now_precise().replace(microsecond=0)


# trace: NFR-EN-04
def to_jst(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.astimezone(JST)


# trace: NFR-EN-04
def iso(value: datetime | None) -> str | None:
    """ISO 8601 with +09:00 (受領補足条件2.1 Date / Time)."""
    if value is None:
        return None
    return value.astimezone(JST).replace(microsecond=0).isoformat()


# trace: NFR-EN-04
def parse_datetime_jst(text: str) -> datetime | None:
    """Parse ISO 8601; naive values are interpreted as JST. Returns None
    when the text is not a datetime.
    """
    try:
        value = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=JST)
    return value.astimezone(JST)
