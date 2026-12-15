FROM python:3.13-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.9.4 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libcairo2 \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf2.0-0 \
    libffi-dev \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

# Install locked production dependencies before copying the application so
# Docker can reuse this layer when only application code changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY . .

RUN useradd --system --uid 10001 --create-home app \
    && mkdir -p /app/logs /app/media /app/static /app/staticfiles \
    && chown app:app /app/logs /app/media /app/static /app/staticfiles

USER app

EXPOSE 9000

CMD ["/bin/sh", "-c", "exec /app/.venv/bin/gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-9000} --workers 1 --timeout 120 --access-logfile - --error-logfile -"]
