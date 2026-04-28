FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/common/ ./common/
COPY backend/review_worker/ ./review_worker/

CMD ["python", "-m", "review_worker.worker"]
