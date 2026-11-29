# VC QR Attendance — middleware
FROM python:3.12-slim

# Non-root user for safety
RUN useradd --create-home --uid 10001 appuser
WORKDIR /app

# Install deps first for better layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code (tests are copied too so you can run validation in-container)
COPY . .

# Persist the local audit DB outside the image
ENV DB_PATH=/data/scans.sqlite3
RUN mkdir -p /data && chown -R appuser /data /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
