# trace: NFR-OM-06, NFR-US-10
"""Infrastructure tables that are not business data.

TestHookState holds the test-only states required by NFR-OM-06 (only
read when test hooks are enabled in a non-production environment).
FormSubmission records one-time screen form tokens so that repeated
submissions of the same screen operation are reflected only once
(NFR-US-10, UI-15).
"""
from django.db import models


# trace: NFR-OM-06
class TestHookState(models.Model):
    key = models.CharField(max_length=50, unique=True)
    value = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "mc_test_hook_state"


# trace: NFR-US-10
class FormSubmission(models.Model):
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "mc_form_submission"
