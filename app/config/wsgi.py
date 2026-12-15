# trace: NFR-EN-08
"""WSGI entry point used by gunicorn (the production-grade server;
Django's runserver is not used in production).
"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
