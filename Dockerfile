# One image for both cloud pieces:
#   daily job:  python scripts/daily_job.py          (Cloud Run job, started by Cloud Scheduler)
#   page + API: uvicorn powerfc.app:app (default)   (Cloud Run service)
FROM python:3.12-slim

# LightGBM needs the OpenMP runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements-cloud.txt .
RUN pip install --no-cache-dir -r requirements-cloud.txt

COPY config/ config/
COPY src/ src/
COPY scripts/daily_job.py scripts/daily_job.py

ENV PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    POWERFC_DATA=/tmp/powerfc

# files copied from Windows may be readable by their owner only: let the runner user read them
RUN chmod -R a+rX /app && useradd --create-home runner
USER runner

CMD ["sh", "-c", "uvicorn powerfc.app:app --host 0.0.0.0 --port ${PORT:-8080}"]
