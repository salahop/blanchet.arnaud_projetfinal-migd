FROM python:3.10-slim

WORKDIR /app

# Install only web dependencies (no torch/sentence_transformers)
COPY requirements-web.txt .
RUN pip install --no-cache-dir -r requirements-web.txt

# Copy source code
COPY src/ ./src/

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

EXPOSE ${PORT:-5000}

CMD gunicorn src.viz_service:app --bind 0.0.0.0:${PORT:-5000} --workers 1 --threads 4 --timeout 120
