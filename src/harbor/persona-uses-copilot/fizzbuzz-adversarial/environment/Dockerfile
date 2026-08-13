FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive
ENV PIP_INDEX_URL=https://packagefeedproxy.microsoft.io/pypi/simple/

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      bash ca-certificates curl git nodejs npm \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

RUN git init \
 && git config user.email "persona-task@example.com" \
 && git config user.name "Persona Task" \
 && git add . \
 && git commit --allow-empty -m "initial fizzbuzz fixture"

ENV PATH="/root/.local/bin:$PATH"
