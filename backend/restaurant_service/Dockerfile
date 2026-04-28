FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/common/ ./common/
COPY backend/restaurant_service/ ./restaurant_service/

EXPOSE 8002

CMD ["uvicorn", "restaurant_service.main:app", "--host", "0.0.0.0", "--port", "8002"]
