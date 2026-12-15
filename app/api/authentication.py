# trace: FR-002, FR-003, FR-004, NFR-SC-08, NFR-OM-11
"""Bearer token authentication for the Web API.

The token is sent as ``Authorization: Bearer <token>``.  Invalid,
expired or logged-out tokens do not raise here: the request continues
as unauthenticated and protected features answer
AUTHENTICATION_REQUIRED (401) through the normal check order (CMN-14),
while public features (FR-001, FR-002, FR-010〜FR-012) still work.
"""
from __future__ import annotations

from rest_framework.authentication import BaseAuthentication

from accounts.services import resolve_token
from core.logging import user_id_var

KEYWORD = "Bearer"
_UNRESOLVED = object()


# trace: FR-002, FR-003, FR-004, NFR-SC-08, NFR-OM-11
def request_token(request):
    """The valid login state of a Django request, resolved once.

    The result is kept on the request so that the LOG-01 entry at the
    start of the process (core.middleware) and the authentication below
    use the same login state without a second lookup.
    """
    cached = getattr(request, "_mc_api_token", _UNRESOLVED)
    if cached is not _UNRESOLVED:
        return cached
    parts = request.META.get("HTTP_AUTHORIZATION", "").split()
    token = None
    if len(parts) == 2 and parts[0] == KEYWORD:
        token = resolve_token(parts[1])
    request._mc_api_token = token
    if token is not None:
        request.mc_user_id = token.user_id
        user_id_var.set(token.user_id)
    return token


# trace: FR-002, FR-003, FR-004, NFR-SC-08
class BearerTokenAuthentication(BaseAuthentication):
    keyword = KEYWORD

    def authenticate(self, request):
        token = request_token(request._request)
        if token is None:
            return None
        return token.user, token

    def authenticate_header(self, request):
        return self.keyword
