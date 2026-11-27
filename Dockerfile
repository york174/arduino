FROM node:22-bookworm-slim AS frontend-build

WORKDIR /workspace
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HARDWARE_ENABLED=false

COPY requirements-render.txt ./
RUN pip install --no-cache-dir -r requirements-render.txt

COPY backend.py plate_detector.py ./
COPY --from=frontend-build /workspace/dist/vehicle-iot/browser ./dist/vehicle-iot/browser

EXPOSE 10000
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 4 --timeout 120 backend:app"]
