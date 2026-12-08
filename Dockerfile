# syntax=docker/dockerfile:1
# ---------------------------------------------------------------------------
# SLR Citation & Web PageRank — single image, two pages (Flask)
# Build:  docker build -t slr-pagerank:latest .
# Run:    docker compose up -d      (port host 9034 -> container 5000)
# ---------------------------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLBACKEND=Agg \
    DATA_DIR=/app/data/outputs

WORKDIR /app

# curl is only needed for the HEALTHCHECK below
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Build the derived SLR dataset (references, citation graph, co-citation).
# Set --build-arg BUILD_DATASET=0 to skip (e.g. offline build that reuses
# the data/derived/*.csv files committed to the repository).
ARG BUILD_DATASET=1
RUN if [ "$BUILD_DATASET" = "1" ]; then \
      python scripts/build_dataset.py --allow-fail; \
    fi

RUN mkdir -p /app/data/outputs /app/data/cache/openalex

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD curl -fsS http://localhost:5000/health || exit 1

# gunicorn: 1 worker x 8 threads. The crawl job registry lives in process memory
# (app/jobs.py), so multiple worker processes would split it and polling would
# hit a worker that never saw the job. One worker + threads keeps it consistent.
# timeout long enough for a 150-page crawl (the crawl itself runs in a
# background thread, not inside the request).
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "8", \
     "--timeout", "300", "--access-logfile", "-", "wsgi:app"]
