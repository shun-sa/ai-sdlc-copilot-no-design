# trace: FR-001, FR-002, FR-003, FR-004, NFR-SC-03, NFR-SC-08
"""Web API for membership and authentication (/api/auth/...)."""

from rest_framework.response import Response

from accounts import services
from core import access, clock
from core.api import ApiView


# trace: FR-001
class RegisterApi(ApiView):
    """POST /api/auth/register (FR-001, no authentication required). 201 with the registered user."""

    def post(self, request):
        data = self.body(request)
        user = services.register_member(
            data.get("email"), data.get("password"), data.get("password_confirmation"), data.get("name")
        )
        return Response(services.user_payload(user, include_registered_at=True), status=201)


# trace: FR-002, NFR-SC-08
class LoginApi(ApiView):
    """POST /api/auth/login (FR-002). Returns the bearer value, its expiry and the user."""

    def post(self, request):
        data = self.body(request)
        result = services.login_api(data.get("email"), data.get("password"))
        return Response(
            {
                "token": result.token,
                "expires_at": clock.iso(result.expires_at),
                "user": services.user_payload(result.user),
            }
        )


# trace: FR-003, NFR-SC-08
class LogoutApi(ApiView):
    """POST /api/auth/logout (FR-003). 204 without body; only the login state of this request ends."""

    access_rule = "login"

    def post(self, request):
        access.require_login(request.user)
        services.logout_api(request.auth)
        return Response(status=204)


# trace: FR-004, NFR-SC-03
class MeApi(ApiView):
    """GET /api/auth/me (FR-004)."""

    access_rule = "login"

    def get(self, request):
        access.require_login(request.user)
        return Response(services.member_profile(request.user))
