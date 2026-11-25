FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml ./
COPY reelflow_worker ./reelflow_worker
RUN pip install --no-cache-dir .

# Run as a non-root user.
RUN useradd --system --create-home reelflow
USER reelflow

EXPOSE 8080
CMD ["python", "-m", "reelflow_worker", "serve"]
