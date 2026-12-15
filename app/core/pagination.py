# trace: NFR-PF-08
"""Page splitting for lists (CMN-35, NFR-PF-08: at most 20 or 50 rows per response)."""

import math


def paginate(queryset_or_list, page: int, page_size: int):
    """Return (rows, meta). Pages beyond the last page return an empty list (no error)."""
    total = len(queryset_or_list) if isinstance(queryset_or_list, list) else queryset_or_list.count()
    total_pages = math.ceil(total / page_size) if total else 0
    if page > total_pages:
        rows = []
    else:
        start = (page - 1) * page_size
        rows = list(queryset_or_list[start : start + page_size])
    meta = {"page": page, "page_size": page_size, "total_count": total, "total_pages": total_pages}
    return rows, meta
