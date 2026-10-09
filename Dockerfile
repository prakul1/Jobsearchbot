FROM python:3.11-slim-bookworm

# The official mcr.microsoft.com/playwright/python image was considered for
# Phase 6, but as of v1.47.0 it ships Python 3.10 (Ubuntu Jammy's default),
# which violates the project's Python 3.11+ requirement. Installing
# Playwright's browser + OS deps directly into python:3.11-slim keeps the
# required Python version and still ends up with the same Chromium binary.

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN playwright install --with-deps chromium

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
