# Multi-stage Dockerfile for Transport Booking App microservices
# Build any service via: docker build --build-arg SERVICE_NAME=gateway -t transport-gateway .

# --- Stage 1: Dependencies ---
FROM python:3.11-slim AS deps

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- Stage 2: Runtime ---
FROM python:3.11-slim AS runtime

ARG SERVICE_NAME=gateway
ENV SERVICE_NAME=${SERVICE_NAME}
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONPATH=/app

WORKDIR /app

# Copy installed packages from deps stage
COPY --from=deps /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=deps /usr/local/bin /usr/local/bin

# Copy shared package (needed by all services)
COPY shared/ ./shared/

# Copy the specific service
COPY services/__init__.py ./services/__init__.py
COPY services/${SERVICE_NAME}/ ./services/${SERVICE_NAME}/

# Copy alembic config for migration support
COPY alembic.ini ./alembic.ini
COPY alembic/ ./alembic/

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD uvicorn services.${SERVICE_NAME}.main:app --host 0.0.0.0 --port 8000
