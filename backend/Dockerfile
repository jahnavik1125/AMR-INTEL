FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY bigdata /app/bigdata
COPY database /app/database
COPY data /app/data
COPY docs /app/docs
COPY scripts /app/scripts

# Pre-fetch official verified WHO datasets & run Phase 2 analytics during cloud image build
# so stateless platforms (Render Free 512 MB) cold-start in <2s without runtime WHO downloads.
# Local docker-compose sets PREBUILD_WHO_DATA=0 and mounts ./data/raw + ./.local_data.
ARG PREBUILD_WHO_DATA=1
RUN if [ "$PREBUILD_WHO_DATA" = "1" ]; then \
      python data/scripts/fetch_who_data.py && \
      python scripts/run_phase2_pipeline.py; \
    fi

EXPOSE 8000

CMD ["python", "scripts/cloud_bootstrap.py"]
