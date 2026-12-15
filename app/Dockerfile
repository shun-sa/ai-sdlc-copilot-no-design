# trace: NFR-EN-01, NFR-EN-03, NFR-EN-04, NFR-EN-05, NFR-EN-08, NFR-OM-05, NFR-SC-11, NFR-SC-21
# Container image for the MiniCommerce application service ("app").
# External network access is needed only while building the image (dependency download, NFR-EN-05).
# VUL-10: the base image is fixed by version tag and content digest (Docker Hub official image python,
# Python 3.12.16 on Debian 13 slim). Update tag and digest together when applying security fixes (NFR-OM-14).
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    LANG=C.UTF-8 \
    TZ=Asia/Tokyo \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt /tmp/requirements.txt
# VUL-10: only the locked versions with matching hashes are installed; pip check fails the build if a
# dependency is missing from the lock file.
RUN pip install --require-hashes --no-deps -r /tmp/requirements.txt && pip check

COPY . /app

EXPOSE 8000

# NFR-OM-05: one start operation brings the service to a request-ready state
# (schema migration is idempotent; gunicorn is the production-grade server required by NFR-EN-08).
CMD ["sh", "-c", "python manage.py migrate --noinput --verbosity 0 && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS:-3} --timeout ${GUNICORN_TIMEOUT:-60} --log-level warning"]
