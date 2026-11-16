# MiniCommerce application image (compose service: app)
# NFR-EN-01 Python 3.12 / NFR-EN-03 Docker / NFR-EN-04 Asia/Tokyo, UTF-8
#
# This image is built for the verification environment (ENV-01):
#   * INSTALL_DEV_TOOLS=true installs pytest / ruff so that the commands of
#     Project AI Steering 9 (`pytest`, `ruff check .`) run inside the
#     container (NFR-OM-06, NFR-EN-11). Build with INSTALL_DEV_TOOLS=false to
#     obtain a runtime-only image.
#   * The default command is the Django development server, which is for the
#     verification environment only and must NOT be used in production. The
#     production Web/AP server configuration depends on the undecided
#     production platform (Project AI Steering 12: OQ-PJ-001, OQ-PJ-003) and
#     is therefore not part of this release.
FROM python:3.12-slim

ARG INSTALL_DEV_TOOLS=true

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LANG=C.UTF-8 \
    TZ=Asia/Tokyo

WORKDIR /srv/app

# Dependencies are fetched only at image build time (NFR-EN-05).
COPY requirements.txt requirements-dev.txt /srv/
RUN pip install --no-cache-dir -r /srv/requirements.txt \
    && if [ "$INSTALL_DEV_TOOLS" = "true" ]; then \
         pip install --no-cache-dir -r /srv/requirements-dev.txt; \
       fi

COPY app/ /srv/app/

EXPOSE 8000

# Verification environment only (see the note above).
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
