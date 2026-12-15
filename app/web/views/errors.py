# trace: SCR-901, NFR-SC-10, NFR-SC-05
"""SCR-901 エラー for 404 / 403 / 500 / CSRF failures; /api paths get
the JSON error format instead.
"""
from __future__ import annotations

from django.http import JsonResponse

from core.errors import NotFound, PermissionDenied, SystemFailure, ValidationFailed
from web.views.base import render_error


# trace: SCR-901
def _is_api(request) -> bool:
    return request.path.startswith("/api/")


# trace: SCR-901
def handler404(request, exception=None):
    if _is_api(request):
        return JsonResponse(NotFound(code="RESOURCE_NOT_FOUND").as_dict(), status=404)
    return render_error(request, "not_found")


# trace: SCR-901
def handler403(request, exception=None):
    if _is_api(request):
        return JsonResponse(PermissionDenied().as_dict(), status=403)
    return render_error(request, "forbidden")


# trace: SCR-901, NFR-SC-10
def handler500(request):
    if _is_api(request):
        return JsonResponse(SystemFailure().as_dict(), status=500)
    return render_error(request, "system")


# trace: SCR-901
def handler400(request, exception=None):
    if _is_api(request):
        return JsonResponse(ValidationFailed().as_dict(), status=400)
    return render_error(request, "not_found")


# trace: NFR-SC-05
def csrf_failure(request, reason=""):
    """Update requests that do not come from this site's own forms are
    refused (NFR-SC-05).
    """
    if _is_api(request):
        return JsonResponse(PermissionDenied().as_dict(), status=403)
    return render_error(request, "forbidden")
