# trace: FR-001, FR-010, FR-020, FR-030, FR-040
"""Root URLConf.

All physical URL paths live in this layer (``config/urls.py``,
``api/urls.py``, ``web/urls.py``) so that the chosen mapping can be realigned
cheaply if an API contract document is supplied later. Business logic never
contains literal URL paths.
"""

from django.urls import include, path

urlpatterns = [
    path("api/", include(("api.urls", "api"), namespace="api")),
    path("", include(("web.urls", "web"), namespace="web")),
]

handler403 = "web.views.error_403"
handler404 = "web.views.error_404"
handler500 = "web.views.error_500"
