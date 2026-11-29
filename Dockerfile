# Stage 1: Build & Runtime for Hugging Face Spaces, Render, or Any Cloud Host
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860

WORKDIR /app

# Install curl for healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user (UID 1000 standard for Hugging Face Spaces)
RUN useradd -m -u 1000 user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

# Install python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source code and artifacts with non-root ownership
COPY --chown=user:user . /app

# Ensure writable directories for runs and data
RUN mkdir -p /app/runs /app/data && chown -R user:user /app

USER user

# Hugging Face Spaces default port
EXPOSE 7860

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD curl -f http://localhost:7860/health || exit 1

# Start ASGI application
CMD ["uvicorn", "forge.ui.app:app", "--host", "0.0.0.0", "--port", "7860"]
