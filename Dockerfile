# ============================================================
# Production Dockerfile for InstaPy Click Farm
# Self-contained: Python app + Chrome + chromedriver
# ============================================================
FROM python:3.11-slim

# Avoid interactive prompts during package installation
ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1

# ---------- System dependencies + Chrome ----------
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget curl gnupg2 unzip \
    # Chrome dependencies
    fonts-liberation libasound2 libatk-bridge2.0-0 libatk1.0-0 \
    libcups2 libdbus-1-3 libgbm1 libgtk-3-0 libnss3 \
    libxcomposite1 libxdamage1 libxrandr2 xdg-utils \
    # Virtual display for headless operation
    xvfb \
    && rm -rf /var/lib/apt/lists/*

# Install Google Chrome stable
RUN wget -q -O - https://dl.google.com/linux/linux_signing_key.pub | gpg --dearmor -o /usr/share/keyrings/google-chrome.gpg \
    && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] http://dl.google.com/linux/chrome/deb/ stable main" > /etc/apt/sources.list.d/google-chrome.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends google-chrome-stable \
    && rm -rf /var/lib/apt/lists/*

# ---------- Python dependencies ----------
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir redis psutil webdriver-manager

# ---------- Application code ----------
COPY . .

# Create data directory for JSON storage
RUN mkdir -p /app/data

# ---------- Expose & Run ----------
EXPOSE 8000

# Use Xvfb wrapper for headless Chrome support
CMD ["sh", "-c", "Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp & export DISPLAY=:99 && python -m uvicorn backend:app --host 0.0.0.0 --port 8000 --workers 1"]
