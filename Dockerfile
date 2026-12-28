# syntax=docker/dockerfile:1.7

FROM ghcr.io/astral-sh/uv:0.13.6 AS uv

FROM python:3.14-slim-bookworm AS build

COPY --from=uv /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /app

# Application dependencies come exclusively from the committed lockfile.
# Gunicorn and WhiteNoise are pinned production-server extras until they are
# added to the project's declared dependencies.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project \
    && uv pip install --python /opt/venv/bin/python \
        "gunicorn==23.0.0" \
        "whitenoise==6.9.0"

COPY . .
RUN DJANGO_DEBUG=true /opt/venv/bin/python manage.py collectstatic --noinput

FROM python:3.14-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}" \
    DJANGO_SETTINGS_MODULE=aranea.settings

# Pango/HarfBuzz are required by WeasyPrint. No compiler or database server
# is needed: psycopg uses its binary wheel and pgvector lives in PostgreSQL.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        fonts-dejavu-core \
        libharfbuzz-subset0 \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        shared-mime-info \
    && apt-get clean \
    && groupadd --system aranea \
    && useradd --system --gid aranea --home-dir /app --no-create-home aranea

WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY --from=build --chown=aranea:aranea /app /app

# A new named volume inherits this ownership, allowing uploads as non-root.
RUN mkdir -p /app/media && chown aranea:aranea /app/media

USER aranea
EXPOSE 8000
STOPSIGNAL SIGTERM

CMD ["gunicorn", "--config", "gunicorn.conf.py", "deploy.wsgi:application"]
