FROM python:3.11-slim AS backend-deps
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM node:20-alpine AS frontend-build
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci --ignore-scripts
COPY frontend/ .
RUN npm run build && ls /static

FROM python:3.11-slim
WORKDIR /app
COPY --from=backend-deps /usr/local/lib/python3.11 /usr/local/lib/python3.11
COPY --from=backend-deps /usr/local/bin /usr/local/bin
COPY --from=frontend-build /static ./static
COPY app/ ./app/
COPY migrations/ ./migrations/
COPY scripts/ ./scripts/

EXPOSE 7860
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
