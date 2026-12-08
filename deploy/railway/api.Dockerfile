FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY backend/app app
COPY backend/alembic.ini .
COPY backend/migrations migrations
COPY docs/demo/images /app/docs/demo/images
COPY deploy/railway/start.py .
USER 10001:10001
CMD ["python", "start.py", "api"]
