FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/common/ ./common/
COPY backend/review_service/ ./review_service/

EXPOSE 8003

CMD ["uvicorn", "review_service.main:app", "--host", "0.0.0.0", "--port", "8003"]
