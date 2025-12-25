FROM python:3.10-slim

# Install system dependencies
RUN apt-get update && apt-get install -y     curl     git     poppler-utils     && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY src/ ./src/

# Create directories
RUN mkdir -p data/flyers

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

CMD ["python", "src/download_flyers.py"]
