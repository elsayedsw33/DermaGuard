FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MODELS_DIR=/models
WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-ml.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt -r requirements-ml.txt
COPY backend/app app
COPY deploy/railway/start.py .
USER 10001:10001
CMD ["python", "start.py", "worker"]
