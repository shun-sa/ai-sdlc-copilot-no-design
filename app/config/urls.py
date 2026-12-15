# trace: NFR-EN-09
"""Root URL configuration: Web API under /api (admin API under
/api/admin) and server-rendered screens.
"""
from django.urls import include, path

urlpatterns = [
    path("api/", include("api.urls")),
    path("", include("web.urls")),
]

handler404 = "web.views.errors.handler404"
handler500 = "web.views.errors.handler500"
handler403 = "web.views.errors.handler403"
handler400 = "web.views.errors.handler400"
