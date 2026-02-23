FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY . /app

ENV RAIL_DB_PATH=/data/rail.db \
    RAIL_IMPORT_DIR=/data/imports

EXPOSE 8000

RUN chmod +x /app/start.sh

CMD ["/app/start.sh"]
