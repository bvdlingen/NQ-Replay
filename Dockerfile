FROM node:22-bookworm-slim AS frontend
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY build.mjs ./
COPY frontend ./frontend
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY backend ./backend
COPY --from=frontend /app/dist ./dist
ENV NQ_HOST=0.0.0.0 PORT=8765 NQ_DATA_DIR=/data NQ_STORAGE_DIR=/app/storage
EXPOSE 8765
CMD ["python", "backend/server.py"]
