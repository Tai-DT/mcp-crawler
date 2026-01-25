# Use an official Python runtime with Selenium pre-installed or install it
FROM python:3.12-slim

# Install system dependencies for Chromium
RUN apt-get update && apt-get install -y \
    wget \
    gnupg \
    unzip \
    curl \
    ca-certificates \
    chromium \
    chromium-driver \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

# Set display port for Chrome
ENV DISPLAY=:99

WORKDIR /app

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir fastapi uvicorn python-multipart

# Copy the rest of the application
COPY . .

# Expose the API port
EXPOSE 8000

# Command to run the API server
CMD ["python", "server_api.py"]
