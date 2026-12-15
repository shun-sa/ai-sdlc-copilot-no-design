# trace: NFR-EN-04, NFR-OM-06
"""System clock in Japan Standard Time.

All business judgements (coupon validity, login state expiry, screen inactivity, order dates) use this clock so
that ENV-01 tests can fix the current time (NFR-OM-06 (1)). Judgements are made in whole seconds (CMN-29).
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from core import testhooks

JST = ZoneInfo("Asia/Tokyo")


# trace: NFR-EN-04, NFR-OM-06
def now() -> datetime:
    """Current time (aware, JST). Sub-second precision is kept; use now_seconds() for judgements."""
    fixed = testhooks.get("fixed_now")
    if fixed:
        try:
            value = datetime.fromisoformat(str(fixed))
        except ValueError:
            value = None
        if value is not None:
            if value.tzinfo is None:
                value = value.replace(tzinfo=JST)
            return value.astimezone(JST)
    return datetime.now(JST)


# trace: NFR-EN-04
def now_seconds() -> datetime:
    """Current time truncated to whole seconds (milliseconds and below are discarded)."""
    return truncate(now())


# trace: NFR-EN-04
def truncate(value: datetime) -> datetime:
    return value.replace(microsecond=0)


# trace: NFR-EN-04
def to_jst(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=JST)
    return value.astimezone(JST)


# trace: NFR-EN-04
def iso(value: datetime | None) -> str | None:
    """ISO 8601 with +09:00 offset, second precision (e.g. 2027-04-01T10:00:00+09:00)."""
    value = to_jst(value)
    if value is None:
        return None
    return value.replace(microsecond=0).isoformat(timespec="seconds")
