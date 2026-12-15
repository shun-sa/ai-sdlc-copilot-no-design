# trace: NFR-OM-01, NFR-OM-18, NFR-SC-04, NFR-SC-06
"""Per-request correlation data (request identifier and logged-in user id) for logs and audit logs.

Request identifier policy (NOQ-09 is still open; this is the implementation choice, not a confirmed requirement):
- An incoming ``X-Request-ID`` is taken over (received constraint 2.1 Request Correlation) only when it is a
  canonical UUID text (8-4-4-4-12 hexadecimal digits with hyphens, 36 characters) and it does not appear in the
  request's credential headers (Authorization / Cookie). It is validated as an external input (NFR-SC-04).
- Reason for the narrow format (NFR-SC-06): no prohibited item can have this shape - login state values are
  43-character URL-safe tokens (API) or 32-character session keys / CSRF values without hyphens, e-mail addresses
  contain '@', phone numbers have at most 11 digits, names and addresses are not fixed hexadecimal groups. A wider
  character set (as before: [A-Za-z0-9._-]{1,64}) could carry a token or a phone number into every log line and the
  audit log, so it is no longer accepted.
- Otherwise (absent, other format, or equal to a credential value) the received value is discarded - never
  logged - and a new random identifier (UUID4, same canonical format) is generated, so every log line keeps one
  machine-parseable identifier (NFR-OM-01) and stays traceable per request (NFR-OM-18).
"""

import contextvars
import re
import uuid

REQUEST_ID_PATTERN = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")

_request_id: contextvars.ContextVar = contextvars.ContextVar("request_id", default=None)
_user_id: contextvars.ContextVar = contextvars.ContextVar("user_id", default=None)


# trace: NFR-OM-18, NFR-SC-04, NFR-SC-06
def resolve_request_id(incoming: str | None, credentials: tuple = ()) -> str:
    """Take over ``incoming`` only when it is a canonical UUID that is not part of a credential header value."""
    if (
        incoming is not None
        and REQUEST_ID_PATTERN.fullmatch(incoming)
        and not any(incoming in value for value in credentials if value)
    ):
        return incoming
    return str(uuid.uuid4())


# trace: NFR-OM-01, NFR-OM-18
def set_request(request_id: str | None, user_id: int | None = None) -> None:
    _request_id.set(request_id)
    _user_id.set(user_id)


# trace: NFR-OM-01, NFR-OM-18
def set_user(user_id: int | None) -> None:
    _user_id.set(user_id)


# trace: NFR-OM-18
def request_id() -> str | None:
    return _request_id.get()


# trace: NFR-OM-01
def user_id() -> int | None:
    return _user_id.get()


# trace: NFR-OM-01, NFR-OM-18
def clear() -> None:
    _request_id.set(None)
    _user_id.set(None)
