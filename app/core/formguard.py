# trace: NFR-US-10
"""One-time tokens for screen update forms (UI-15, CMN-22).

Each rendered form carries a fresh random token. The first submission
consumes it; a repeated submission of the same rendered form (double
click while processing) is detected and not executed again. An operation
made after completion uses a newly rendered form, i.e. it is a new
operation.
"""
from __future__ import annotations

import secrets
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import FormSubmission

FIELD_NAME = "form_token"


def issue() -> str:
    return secrets.token_urlsafe(24)


def consume(token: str | None) -> bool:
    """True when the submission may be processed, False when the same
    form was already submitted.
    """
    if not token or not isinstance(token, str) or len(token) > 64:
        return True
    now = timezone.now()
    try:
        with transaction.atomic():
            FormSubmission.objects.create(token=token, created_at=now)
    except IntegrityError:
        return False
    FormSubmission.objects.filter(created_at__lt=now - timedelta(days=1)).delete()
    return True
