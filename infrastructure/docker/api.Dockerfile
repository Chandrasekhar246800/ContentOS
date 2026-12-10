FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install minimal system dependencies for psycopg/healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy API package metadata and source
COPY apps/api /app/apps/api
COPY services /app/services

# Install editable API package + dev test/lint tools
RUN pip install --upgrade pip && \
    pip install -e "/app/apps/api[dev]"

ENV PYTHONPATH=/app:/app/apps/api/src

EXPOSE 8000
