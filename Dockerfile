# Base image: Python 3.12 slim Debian Bookworm
FROM python:3.12-slim-bookworm

# Environment settings for deterministic, unbuffered Python and offline Hugging Face operation
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/opt/huggingface_cache \
    HF_MODEL_REVISION=1110a243fdf4706b3f48f1d95db1a4f5529b4d41 \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    PORT=5000

# Install required system packages:
# - curl: healthcheck probing
# - libgomp1: OpenMP support required by PyTorch and FAISS CPU
# - libfreetype6: Font rendering support required by ReportLab
# - ca-certificates: Secure TLS verification
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libgomp1 \
    libfreetype6 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Create dedicated non-root user and group
RUN groupadd -g 1001 appuser && \
    useradd -u 1001 -g appuser -s /bin/bash -m appuser

# Set up isolated virtual environment in /opt/venv
ENV VIRTUAL_ENV=/opt/venv
RUN python3 -m venv $VIRTUAL_ENV
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

# Install Python runtime dependencies:
# 1. Install CPU-only PyTorch first to prevent downloading multi-gigabyte CUDA binaries in CPU environments
RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu \
    "torch>=2.0.0"

# 2. Copy and install declared project dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir gunicorn==23.0.0

# 3. Provision the sentence-transformers embedding model into image cache during build time
# Pinned to verified revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41
RUN mkdir -p /opt/huggingface_cache && \
    HF_HUB_OFFLINE=0 TRANSFORMERS_OFFLINE=0 python -c \
    "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', revision='1110a243fdf4706b3f48f1d95db1a4f5529b4d41')"

# Copy application source code (filtered strictly by .dockerignore)
COPY --chown=appuser:appuser . .

# Ensure required runtime directories exist with correct permissions for the non-root user
# Normalize line endings for entrypoint.sh in case source was checked out with CRLF on Windows
RUN sed -i 's/\r$//' /app/entrypoint.sh && \
    chmod +x /app/entrypoint.sh && \
    mkdir -p /app/storage/pdfs /app/logs /app/instance && \
    chown appuser:appuser /app/storage /app/storage/pdfs /app/logs /app/instance

# Switch to non-root user
USER appuser

EXPOSE 5000

# Container healthcheck using existing public /api/health endpoint
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:5000/api/health || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "4", "--timeout", "120", "app:app"]
