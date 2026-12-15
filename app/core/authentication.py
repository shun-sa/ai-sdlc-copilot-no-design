# trace: NFR-SC-08
"""Web API login state authentication: ``Authorization: Bearer <token>``.

Unknown, expired (processing time in seconds >= expiry, CMN-09 / CMN-29) or logged-out values are treated as not
logged in; endpoints that require login then answer 401 AUTHENTICATION_REQUIRED. Only the SHA-256 digest of the
value is stored, never the value itself (NFR-SC-06, NFR-SC-08).
"""

import hashlib

from rest_framework.authentication import BaseAuthentication

from core import clock, request_context


def token_digest(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class BearerTokenAuthentication(BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        from accounts.models import ApiToken

        header = request.META.get("HTTP_AUTHORIZATION", "")
        parts = header.split()
        if len(parts) != 2 or parts[0] != self.keyword or not parts[1]:
            return None
        token = ApiToken.objects.select_related("user").filter(key_digest=token_digest(parts[1])).first()
        if token is None:
            return None
        if clock.now_seconds() >= token.expires_at:
            return None
        request_context.set_user(token.user.pk)
        return token.user, token

    def authenticate_header(self, request):
        return self.keyword
