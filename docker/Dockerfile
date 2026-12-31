# Xây frontend, sau đó đóng gói backend Python + frontend vào một image dùng chung cho api và worker.
FROM node:20-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app/backend-python
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY backend-python/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend-python/eam ./eam
COPY backend-python/scripts ./scripts
COPY backend-python/webmail_sim ./webmail_sim
COPY backend-python/migrations ./migrations
COPY --from=frontend /app/frontend/dist /app/frontend/dist
EXPOSE 8080
CMD ["python", "-m", "eam.server"]
