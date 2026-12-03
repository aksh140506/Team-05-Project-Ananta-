# Production Dockerfile for BankSathi FastAPI Backend (Render)
# Build context: repository root (.)

FROM python:3.11-slim

# Prevent Python from writing .pyc files and enable unbuffered stdout/stderr logs
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Set working directory to backend so `app.main:app` resolves cleanly
WORKDIR /app/backend

# Install Python dependencies first to maximize Docker build layer caching
COPY backend/requirements.txt ./requirements.txt
RUN pip install --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy only the FastAPI backend runtime package
COPY backend/app ./app

# Run as a non-root user with write access to /app (supports optional local SQLite fallback)
RUN addgroup --system appgroup \
    && adduser --system --ingroup appgroup --home /app appuser \
    && chown -R appuser:appgroup /app

USER appuser

# Default local port (Render dynamically injects PORT at runtime)
EXPOSE 8000

# Bind to 0.0.0.0 and Render's dynamic PORT (fallback 8000 locally);
# trust Render reverse-proxy headers so per-client rate limiting sees real IPs
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
