# Use a standard, lightweight Python image
FROM python:3.12-slim-bookworm

# 1. Install uv by copying the binary from the official image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# 2. Configure optimization settings
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

# Set the working directory
WORKDIR /app

# Install system dependencies required by WeasyPrint
RUN apt-get update && apt-get install -y --no-install-recommends \
    libcairo2 \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf2.0-0 \
    libffi-dev \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*


# 3. Copy only dependency files first to utilize Docker layer caching
COPY pyproject.toml uv.lock ./

# 4. Install dependencies without installing the actual project source code
RUN uv sync --frozen --no-cache --no-install-project

# 5. Copy the remaining application source code
COPY . .

# 6. Run the final sync to install the project itself
RUN uv sync --frozen --no-cache

# Expose your application port (e.g., 8000 for FastAPI)
EXPOSE 9000

# Run your application via the virtual environment's binary path with 3 gunicorn workers
CMD ["/app/.venv/bin/gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:9000", "--workers", "3", "--timeout", "120", "--access-logfile", "-", "--error-logfile", "-"]
