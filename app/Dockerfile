# trace: NFR-OM-05, NFR-EN-03, NFR-EN-08, NFR-PF-16
# MiniCommerce application image (NFR-EN-01 Python 3.12, NFR-EN-03 Docker Compose, NFR-EN-08 production WSGI server)
# Base image pinned to a patch-version tag and its digest for reproducible builds (VUL-10).
# Update tag and digest together; then re-run the dependency / image vulnerability checks (NFR-SC-11, NFR-SC-29).
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Tokyo \
    LANG=C.UTF-8

WORKDIR /app

COPY requirements.txt /app/requirements.txt
# pip itself is pinned to a release without known vulnerabilities (NFR-SC-11, VUL-09) before installing.
# requirements.txt pins every package including transitive ones; --no-deps installs exactly that set and
# `pip check` fails the build if the pinned set is incomplete or inconsistent (VUL-10).
RUN pip install --no-cache-dir pip==26.3.1 \
    && pip install --no-cache-dir --no-deps -r /app/requirements.txt \
    && pip check

COPY . /app

RUN useradd --create-home --uid 1000 appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# Apply migrations, then serve with gunicorn (one start operation makes the service ready: NFR-OM-05).
# The number of worker processes is not fixed here (NFR-PF-16): gunicorn reads WEB_CONCURRENCY
# (default below, overridden by compose.yaml / .env) and GUNICORN_CMD_ARGS, so the processing
# capacity is increased by configuration only (app/README.md "処理能力の増強").
ENV WEB_CONCURRENCY=3
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --timeout 60 --preload"]
