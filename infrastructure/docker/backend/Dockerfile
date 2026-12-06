# syntax=docker/dockerfile:1.7
# PropIntel UAE API image. Build context: the repository root.
#   docker build -f infrastructure/docker/backend/Dockerfile --target prod -t propintel/api:local .
# Targets:
#   deps  pinned runtime dependencies only (cached layer)
#   dev   deps + test tools; source is bind-mounted by docker-compose.dev.yml
#   prod  deps + source, runs as a non-root user

ARG PYTHON_VERSION=3.12

FROM python:${PYTHON_VERSION}-slim-bookworm AS base
LABEL org.opencontainers.image.title="propintel-api" \
      org.opencontainers.image.description="PropIntel UAE API, pipelines and agents" \
      com.propintel.project="propintel"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app
# libgomp1: OpenMP runtime needed by XGBoost and scikit-learn.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 10001 propintel
WORKDIR /app

FROM base AS deps
COPY backend/requirements.lock /tmp/requirements.lock
RUN pip install -r /tmp/requirements.lock

FROM deps AS dev
COPY backend/requirements-dev.lock /tmp/requirements-dev.lock
RUN pip install -r /tmp/requirements-dev.lock
COPY backend/ /app/
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM deps AS prod
COPY --chown=propintel:propintel backend/alembic.ini /app/alembic.ini
COPY --chown=propintel:propintel backend/migrations /app/migrations
COPY --chown=propintel:propintel backend/app /app/app
USER propintel
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--proxy-headers"]
