# trace: FR-002, FR-003, FR-004, NFR-SC-08, NFR-SC-06
"""Bearer token authentication for the Web API (NFR-SC-08).

``Authorization: Bearer <token>``. The token is issued by FR-002, is valid for
24 hours and is invalidated by FR-003. A missing, unknown or expired token on
an endpoint that needs authentication results in AUTHENTICATION_REQUIRED (401).
The header value is never logged (NFR-SC-06).
"""

from rest_framework.authentication import BaseAuthentication

from core.errors import AppError
from core.services import accounts
from core.services.common import now

KEYWORD = "Bearer"


# trace: FR-002, FR-003, NFR-SC-08
class BearerTokenAuthentication(BaseAuthentication):
    """Resolve the login state of the request, if any."""

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0] != KEYWORD:
            raise AppError.authentication_required()
        token = accounts.resolve_api_token(parts[1], now())
        if token is None:
            raise AppError.authentication_required()
        request.api_token = token
        return token.user, token

    def authenticate_header(self, request) -> str:
        return KEYWORD
