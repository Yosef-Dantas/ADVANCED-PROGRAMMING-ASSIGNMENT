FROM node:20-alpine AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIGIA_DADOS=/app/backend/dados \
    VIGIA_PYTHON=/usr/local/bin/python \
    VIGIA_DEVICE=cpu \
    VIGIA_FACE_HOME=/app/backend/dados/insightface \
    YOLO_CONFIG_DIR=/app/backend/dados/ultralytics \
    YOLO_AUTOINSTALL=false

WORKDIR /tmp/requirements
COPY backend/requirements.txt backend/requirements-biometria.txt ./
COPY backend/ia/requirements.txt ./requirements-ia.txt
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential libgl1 libglib2.0-0 && \
    python -m pip install --no-cache-dir --upgrade pip && \
    python -m pip install --no-cache-dir torch torchvision \
      --index-url https://download.pytorch.org/whl/cpu && \
    python -m pip install --no-cache-dir \
      -r requirements-biometria.txt -r requirements-ia.txt && \
    apt-get purge -y --auto-remove build-essential && \
    rm -rf /var/lib/apt/lists/* /root/.cache

WORKDIR /app
COPY backend/ ./backend/
COPY --from=frontend /build/frontend/dist ./frontend/dist/
RUN mkdir -p /app/backend/dados && useradd --create-home --uid 10001 vigia && \
    chown -R vigia:vigia /app

USER vigia
EXPOSE 3001
VOLUME ["/app/backend/dados"]
HEALTHCHECK --interval=15s --timeout=5s --start-period=45s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3001/api/saude', timeout=3)" || exit 1
CMD ["python", "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "3001"]
