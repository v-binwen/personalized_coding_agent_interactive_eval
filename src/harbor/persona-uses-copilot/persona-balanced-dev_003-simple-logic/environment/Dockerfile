FROM python:3.11-slim

ENV DEBIAN_FRONTEND=noninteractive
ENV PIP_INDEX_URL=https://packagefeedproxy.microsoft.io/pypi/simple/

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      bash ca-certificates curl git nodejs npm \
 && rm -rf /var/lib/apt/lists/* \
 && pip install pytest pytest-cov requests

WORKDIR /app
COPY . /app

RUN git init \
 && git config user.email "persona-task@example.com" \
 && git config user.name "Persona Task" \
 && git add . \
 && git commit -m "initial fibonacci fixture"

ENV PYTHONPATH=/app
ENV PATH="/root/.local/bin:$PATH"
