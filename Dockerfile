FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MALLOC_ARENA_MAX=2 \
    TZ=Asia/Ho_Chi_Minh

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt orjson psutil

COPY core /app/core
COPY entities /app/entities
COPY environment /app/environment
COPY visualizer /app/visualizer
COPY tools /app/tools
COPY main.py dashboard.py settings.json settings.server.json /app/

RUN mkdir -p /app/Ecosystem_Workspace /app/Ecosystem_Backup /app/reports

EXPOSE 8765
