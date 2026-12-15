# Worker Dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY apps/api/pyproject.toml .
RUN pip install --no-cache-dir -e .[dev]

# Copy application code
COPY apps/api/app ./app
COPY packages/contracts ./packages/contracts

# Create non-root user
RUN useradd --create-home --shell /bin/bash app && chown -R app:app /app
USER app

CMD ["celery", "-A", "app.workers.celery_app", "worker", "--loglevel=INFO", "--concurrency=4"]