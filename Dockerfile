# syntax=docker/dockerfile:1

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates antiword catdoc \
  && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src

RUN python -m pip install --upgrade pip \
  && python -m pip install --no-cache-dir .

RUN mkdir -p /etc/inspoflow /data/inspoflow/output

# Default: run DB worker (override command for one-off CLI job)
CMD ["inspoflow-db-worker", "--config", "/etc/inspoflow/config.toml", "--batch-size", "5", "--poll-interval", "2"]
