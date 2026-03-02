FROM python:3.10-slim

# poppler-utils needed by pdf2image for PDF→image conversion
RUN apt-get update && apt-get install -y \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code and pipeline scripts
COPY src/ ./src/
COPY config/pipeline_config.yaml ./config/pipeline_config.yaml
COPY run_weekly_pipeline.py run_batch_extraction.py normalize_outputs.py ./
COPY evaluate_normalization.py test_normalization.py ./

# Create data and log directories
RUN mkdir -p data/flyers data/output data/normalized_output logs

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

CMD ["python", "run_weekly_pipeline.py"]
