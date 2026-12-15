# trace: NFR-SC-04, NFR-EN-04, NFR-PF-08, NFR-LG-02, NFR-SC-10
# trace: NFR-US-10, NFR-OM-06, NFR-OM-01, NFR-OM-18, NFR-SC-06, FR-011
# trace: FR-032
"""Shared building blocks: input normalisation (CMN-13/15/18), clock
(CMN-29), tax-included price (CMN-30/32), pagination (CMN-35), error
types (ERR-01..08, CMN-16), one-time form tokens (UI-15), test hooks
(NFR-OM-06) and JSON Lines logging (NFR-OM-01 / NFR-SC-06)."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, date, datetime, timedelta

import pytest

from catalog.models import Supplier
from core import clock, formguard, testhooks
from core import models as core_models
from core.errors import (
    AppError,
    AuthenticationRequired,
    BusinessError,
    FieldErrors,
    InvalidCredentials,
    NotFound,
    PaymentServiceError,
    PermissionDenied,
    SystemFailure,
    ValidationFailed,
)
from core.logging import (
    JsonLinesFormatter,
    exception_location,
    log_event,
    log_system_error,
    request_id_var,
)
from core.money import incl_tax
from core.pagination import paginate, parse_page
from core.text import (
    INT_SATURATION,
    int_from_json_literal,
    parse_id,
    parse_int,
    strip_ws,
    text_or_none,
)


# trace: NFR-SC-04
class TestTextNormalisation:
    def test_strip_removes_half_full_width_spaces_tabs_and_newlines(self):
        assert strip_ws(" \u3000\t\r\nabc\n\t\u3000 ") == "abc"

    def test_inner_spaces_are_kept(self):
        assert strip_ws(" a b\u3000c ") == "a b\u3000c"

    def test_text_or_none(self):
        assert text_or_none(None) is None
        assert text_or_none(123) is None
        assert text_or_none("  x ") == "x"


# trace: NFR-SC-04
class TestParseInt:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            (5, 5),
            ("5", 5),
            (" 12 ", 12),
            ("+7", 7),
            ("-3", -3),
            ("007", 7),
            ("0", 0),
        ],
    )
    def test_integers(self, raw, expected):
        assert parse_int(raw) == expected

    @pytest.mark.parametrize(
        "raw", [True, False, 1.5, "1.5", "1e3", "abc", "", " ", None, [], {}, "１２"]
    )
    def test_non_integers(self, raw):
        assert parse_int(raw) is None

    def test_one_hundred_significant_digits_are_exact(self):
        digits = "9" * 100
        assert parse_int(digits) == int(digits)

    def test_more_than_one_hundred_digits_never_build_a_huge_value(self):
        assert parse_int("9" * 101) == INT_SATURATION
        assert parse_int("-" + "9" * 101) == -INT_SATURATION
        assert parse_int(10**200) == INT_SATURATION
        assert parse_int(-(10**200)) == -INT_SATURATION

    def test_leading_zeros_do_not_count_as_digits(self):
        assert parse_int("0" * 150 + "1") == 1

    def test_json_literal_hook(self):
        assert int_from_json_literal("42") == 42
        assert int_from_json_literal("-42") == -42
        assert int_from_json_literal("1" * 101) == INT_SATURATION


# trace: NFR-SC-04
class TestParseId:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("1", 1),
            (1, 1),
            ("9223372036854775807", 9223372036854775807),
        ],
    )
    def test_positive_64bit_identifiers(self, raw, expected):
        assert parse_id(raw) == expected

    @pytest.mark.parametrize(
        "raw", ["0", "-1", "9223372036854775808", "abc", "1.0", "", None, True]
    )
    def test_values_that_are_not_identifiers(self, raw):
        assert parse_id(raw) is None


# trace: NFR-EN-04
class TestClock:
    def test_now_truncates_below_seconds(self, monkeypatch):
        monkeypatch.setattr(
            clock,
            "now_precise",
            lambda: datetime(2027, 4, 30, 23, 59, 59, 900000, tzinfo=clock.JST),
        )
        assert clock.now() == datetime(2027, 4, 30, 23, 59, 59, tzinfo=clock.JST)

    def test_now_precise_is_jst_without_hooks(self, db):
        value = clock.now_precise()
        assert value.utcoffset() == timedelta(hours=9)

    def test_iso_is_iso8601_with_plus_0900(self):
        utc = datetime(2027, 4, 1, 1, 0, 0, 123456, tzinfo=UTC)
        assert clock.iso(utc) == "2027-04-01T10:00:00+09:00"
        assert clock.iso(None) is None

    def test_to_jst(self):
        assert clock.to_jst(None) is None
        assert clock.to_jst(datetime(2027, 4, 1, 0, 0, tzinfo=UTC)).hour == 9

    def test_parse_datetime_jst(self):
        assert clock.parse_datetime_jst("2027-04-01T10:00:00") == datetime(
            2027, 4, 1, 10, tzinfo=clock.JST
        )
        assert clock.parse_datetime_jst("2027-04-01T01:00:00+00:00") == datetime(
            2027, 4, 1, 10, tzinfo=clock.JST
        )
        assert clock.parse_datetime_jst("not a date") is None
        assert clock.parse_datetime_jst(None) is None


# trace: NFR-LG-02
class TestIncludingTax:
    @pytest.mark.parametrize(
        "price, expected",
        [(0, 0), (1, 1), (9, 9), (10, 11), (999, 1098), (1000, 1100), (1234, 1357)],
    )
    def test_price_times_110_over_100_truncated(self, price, expected):
        assert incl_tax(price) == expected


# trace: NFR-PF-08, FR-011, FR-032
class TestPagination:
    def test_page_omitted_is_one(self):
        errors = FieldErrors()
        assert parse_page(None, errors) == 1
        assert not errors

    def test_valid_page(self):
        errors = FieldErrors()
        assert parse_page("3", errors) == 3
        assert not errors

    @pytest.mark.parametrize("raw", ["0", "-1", "a", "1.5", ""])
    def test_invalid_page_is_input_error(self, raw):
        errors = FieldErrors()
        parse_page(raw, errors)
        assert errors.has("page")

    def test_paginate_counts_and_slices(self, db):
        for number in range(45):
            Supplier.objects.create(code=f"S{number:03d}", name="x")
        queryset = Supplier.objects.order_by("code")
        items, meta = paginate(queryset, 3, 20)
        assert meta == {"page": 3, "page_size": 20, "total_count": 45, "total_pages": 3}
        assert [s.code for s in items] == [f"S{n:03d}" for n in range(40, 45)]

    def test_page_beyond_total_returns_empty_list(self, db):
        Supplier.objects.create(code="S1", name="x")
        items, meta = paginate(Supplier.objects.all(), 2, 20)
        assert items == []
        assert meta["total_pages"] == 1

    def test_zero_rows_give_zero_pages(self, db):
        items, meta = paginate(Supplier.objects.all(), 1, 50)
        assert items == [] and meta["total_count"] == 0 and meta["total_pages"] == 0


# trace: NFR-SC-10
class TestErrorTypes:
    @pytest.mark.parametrize(
        "error, status, code",
        [
            (ValidationFailed(), 400, "VALIDATION_ERROR"),
            (AuthenticationRequired(), 401, "AUTHENTICATION_REQUIRED"),
            (InvalidCredentials(), 401, "INVALID_CREDENTIALS"),
            (PermissionDenied(), 403, "PERMISSION_DENIED"),
            (NotFound(), 404, "NOT_FOUND"),
            (BusinessError(), 409, "BUSINESS_ERROR"),
            (PaymentServiceError(), 502, "PAYMENT_SERVICE_ERROR"),
            (SystemFailure(), 500, "INTERNAL_ERROR"),
        ],
    )
    def test_status_mapping(self, error, status, code):
        assert error.status == status
        assert error.code == code
        body = error.as_dict()["error"]
        assert set(body) == {"code", "message", "details", "context"}
        assert body["details"] == [] and body["context"] == {}
        assert body["message"]

    def test_code_message_and_context_override(self):
        error = BusinessError("理由", code="CART_EMPTY", context={"a": 1})
        assert error.as_dict() == {
            "error": {"code": "CART_EMPTY", "message": "理由", "details": [], "context": {"a": 1}}
        }

    def test_field_errors_reports_every_field_at_once(self):
        errors = FieldErrors()
        errors.add("email", "r1")
        errors.add("name", "r2")
        assert errors.has("email") and not errors.has("password")
        with pytest.raises(ValidationFailed) as raised:
            errors.raise_if_any()
        assert raised.value.details == [
            {"field": "email", "reason": "r1"},
            {"field": "name", "reason": "r2"},
        ]

    def test_no_field_errors_does_not_raise(self):
        FieldErrors().raise_if_any()

    def test_base_error_is_system_error(self):
        assert AppError().status == 500


# trace: NFR-US-10
class TestFormGuard:
    def test_tokens_are_unique(self):
        assert formguard.issue() != formguard.issue()

    def test_second_submission_of_same_form_is_detected(self, db):
        token = formguard.issue()
        assert formguard.consume(token) is True
        assert formguard.consume(token) is False

    @pytest.mark.parametrize("token", [None, "", 123, "x" * 65])
    def test_missing_or_unusable_tokens_are_not_blocked(self, db, token):
        assert formguard.consume(token) is True

    def test_tokens_older_than_one_day_are_purged(self, db):
        core_models.FormSubmission.objects.create(
            token="old", created_at=datetime.now(UTC) - timedelta(days=2)
        )
        formguard.consume(formguard.issue())
        assert not core_models.FormSubmission.objects.filter(token="old").exists()


# trace: NFR-OM-06
class TestTestHooks:
    def test_disabled_by_default(self, db):
        assert testhooks.enabled() is False
        assert testhooks.fixed_now() is None
        assert testhooks.payment_mock_config() == {"mode": "normal", "delay_seconds": 0.0}
        assert testhooks.order_placement_failure() is False
        with pytest.raises(RuntimeError):
            testhooks.set_state(testhooks.CLOCK, {"fixed": "2027-04-01T00:00:00+09:00"})
        with pytest.raises(RuntimeError):
            testhooks.clear_state()

    def test_never_enabled_in_production(self, db, settings):
        settings.MC_TEST_HOOKS_ENABLED = True
        settings.MC_ENVIRONMENT = "production"
        assert testhooks.enabled() is False

    def test_states_when_enabled(self, db, settings):
        settings.MC_TEST_HOOKS_ENABLED = True
        testhooks.set_state(testhooks.CLOCK, {"fixed": "2027-04-30T23:59:59.900+09:00"})
        testhooks.set_state(testhooks.PAYMENT_MOCK, {"mode": "unreachable", "delay_seconds": 3})
        testhooks.set_state(testhooks.FAILURE, {"order_placement": True})
        assert testhooks.fixed_now() == datetime(2027, 4, 30, 23, 59, 59, 900000, tzinfo=clock.JST)
        assert clock.now() == datetime(2027, 4, 30, 23, 59, 59, tzinfo=clock.JST)
        assert testhooks.payment_mock_config() == {"mode": "unreachable", "delay_seconds": 3.0}
        assert testhooks.order_placement_failure() is True
        testhooks.clear_state(testhooks.CLOCK)
        assert testhooks.fixed_now() is None
        assert testhooks.get_state(testhooks.FAILURE) == {"order_placement": True}
        testhooks.clear_state()
        assert testhooks.get_state(testhooks.FAILURE) is None

    def test_unknown_payment_mode_falls_back_to_normal(self, db, settings):
        settings.MC_TEST_HOOKS_ENABLED = True
        testhooks.set_state(testhooks.PAYMENT_MOCK, {"mode": "bogus"})
        assert testhooks.payment_mock_config()["mode"] == "normal"

    def test_clock_state_without_fixed_value_is_ignored(self, db, settings):
        settings.MC_TEST_HOOKS_ENABLED = True
        testhooks.set_state(testhooks.CLOCK, {})
        assert testhooks.fixed_now() is None


# trace: NFR-OM-01, NFR-OM-18, NFR-SC-06
class TestJsonLinesLogging:
    def _record(self, **kwargs):
        record = logging.LogRecord(
            "minicommerce.app", logging.INFO, __file__, 1, "event", None, None
        )
        for key, value in kwargs.items():
            setattr(record, key, value)
        return record

    def test_structured_fields_and_request_id(self):
        token = request_id_var.set("req-1")
        try:
            line = JsonLinesFormatter().format(
                self._record(fields={"event": "login", "result": "success"})
            )
        finally:
            request_id_var.reset(token)
        payload = json.loads(line)
        assert payload["request_id"] == "req-1"
        assert payload["event"] == "login" and payload["result"] == "success"
        assert payload["level"] == "INFO"
        assert payload["timestamp"].endswith("+09:00")
        assert "\n" not in line

    def test_plain_message_and_exception_type_only(self):
        try:
            raise ValueError("secret@example.com")
        except ValueError:
            record = self._record(exc_info=sys.exc_info())
        payload = json.loads(JsonLinesFormatter().format(record))
        assert payload["message"] == "event"
        assert payload["exception_type"] == "ValueError"
        assert "secret@example.com" not in json.dumps(payload)

    def test_log_event_passes_fields(self, caplog):
        with caplog.at_level(logging.INFO, logger="minicommerce.app"):
            log_event("minicommerce.app", "ev", result="ok")
        assert caplog.records[-1].fields == {"event": "ev", "result": "ok"}

    def test_system_error_log_has_type_and_location_but_no_message_values(self, caplog):
        try:
            date.fromisoformat("password-123")
        except ValueError as exc:
            location = exception_location(exc)
            with caplog.at_level(logging.ERROR, logger="minicommerce.error"):
                log_system_error(exc)
        assert location is None or "password-123" not in location
        fields = caplog.records[-1].fields
        assert fields["exception_type"] == "ValueError"
        assert "password-123" not in json.dumps(fields, default=str)

    def test_exception_location_points_to_innermost_project_frame(self):
        try:
            clock.iso("not-a-datetime")
        except AttributeError as exc:
            location = exception_location(exc)
        assert location.replace("\\", "/").startswith("core/clock.py:")
        assert location.endswith(" iso")
