# trace: FR-011, FR-032, FR-040, FR-041, NFR-PF-08
"""Page-number pagination shared by the paginated lists (CMN-35)."""
from __future__ import annotations

from core.errors import FieldErrors
from core.text import parse_int


# trace: FR-011, FR-032, FR-040, FR-041
def parse_page(raw, errors: FieldErrors, field: str = "page") -> int:
    """Page number: 1 or more; omitted means 1. Invalid values are
    recorded as input errors.
    """
    if raw is None:
        return 1
    number = parse_int(raw)
    if number is None:
        errors.add(field, "ページ番号は1以上の整数で指定してください。")
        return 1
    if number < 1:
        errors.add(field, "ページ番号は1以上の整数で指定してください。")
        return 1
    return number


# trace: FR-011, FR-032, FR-040, FR-041, NFR-PF-08
def paginate(queryset, page: int, page_size: int):
    """Slice a queryset; pages beyond the last page return an empty list
    (no error).
    """
    total_count = queryset.count()
    total_pages = (total_count + page_size - 1) // page_size if total_count else 0
    start = (page - 1) * page_size
    items = list(queryset[start:start + page_size]) if page <= total_pages else []
    meta = {
        "page": page,
        "page_size": page_size,
        "total_count": total_count,
        "total_pages": total_pages,
    }
    return items, meta
