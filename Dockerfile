FROM python:3.10-slim

WORKDIR /app

# Install system dependencies if required by pandas/numpy
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first to leverage Docker layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy all project files
COPY . .

# Pre-fetch the data to populate the SQLite DB so it's ready when the container starts
RUN python data_pipeline.py

# Expose the API port
EXPOSE 8000

# Start the FastAPI server on 0.0.0.0
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
