FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 TZ=America/Costa_Rica
RUN apt-get update && apt-get install -y --no-install-recommends tzdata curl libexpat1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY osa ./osa
COPY entrypoint.sh .
RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=10s --start-period=600s CMD curl -fs http://localhost:${PORT:-8000}/api/health || exit 1
CMD ["./entrypoint.sh"]
