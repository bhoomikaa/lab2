FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/common/ ./common/
COPY backend/restaurant_worker/ ./restaurant_worker/

CMD ["python", "-m", "restaurant_worker.worker"]
