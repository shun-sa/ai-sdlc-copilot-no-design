# trace: NFR-EN-02
"""Database helpers."""

from django.db import connection
from django.db.models import F
from django.db.models.functions import Collate


def codepoint_order(field_name: str):
    """Expression ordering text by Unicode code point (CMN-36). PostgreSQL uses the "C" collation."""
    if connection.vendor == "postgresql":
        return Collate(F(field_name), "C")
    return F(field_name)
