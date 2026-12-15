# trace: NFR-EN-08, NFR-EN-09
"""WSGI entry point served by gunicorn (NFR-EN-08: no Django development server in production)."""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
