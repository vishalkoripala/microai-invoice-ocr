FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MICROAI_ENV=production \
    MICROAI_HOST=0.0.0.0 \
    MICROAI_PORT=8000 \
    TESSERACT_PATH=/usr/bin/tesseract

# Install Tesseract OCR, Poppler utilities, and minimal system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY run.py pytest.ini ./

# Create non-root service user and persistent storage directory
RUN useradd -m -u 10001 microai && \
    mkdir -p /app/storage/uploads /app/storage/ocr_debug /app/storage/logs && \
    chown -R microai:microai /app

USER microai

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -f http://localhost:8000/api/health || exit 1

CMD ["python", "run.py"]

