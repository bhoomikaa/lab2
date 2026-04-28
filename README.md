# Yelp Prototype - Lab 2

Distributed Yelp clone built with microservices architecture, Docker, Kubernetes, Kafka, MongoDB, and Redux.

## Architecture Overview

```
                    ┌──────────────┐
                    │   Frontend   │
                    │  (React +    │
                    │   Redux)     │
                    └──────┬───────┘
                           │ nginx reverse proxy
          ┌────────────────┼────────────────┐
          │                │                │
  ┌───────▼──────┐ ┌──────▼───────┐ ┌──────▼──────┐ ┌──────────────┐
  │ User Service │ │ Restaurant   │ │ Review      │ │ Owner        │
  │ (Port 8001)  │ │ Service      │ │ Service     │ │ Service      │
  │ Auth, Users, │ │ (Port 8002)  │ │ (Port 8003) │ │ (Port 8004)  │
  │ Prefs, Favs  │ │              │ │             │ │              │
  └──────┬───────┘ └──────┬───────┘ └──────┬──────┘ └──────┬───────┘
         │                │                │               │
         │      ┌─────────▼────────────────▼──┐            │
         │      │         Apache Kafka        │            │
         │      │  Topics: review.created,    │            │
         │      │  review.updated,            │            │
         │      │  review.deleted,            │            │
         │      │  restaurant.created,        │            │
         │      │  restaurant.updated,        │            │
         │      │  restaurant.claimed,        │            │
         │      │  user.created, user.updated │            │
         │      └─────────┬───────────────┬───┘            │
         │                │               │                │
         │      ┌─────────▼──────┐ ┌──────▼──────┐        │
         │      │ Review Worker  │ │ Restaurant  │        │
         │      │ (Consumer)     │ │ Worker      │        │
         │      │ Updates rating │ │ (Consumer)  │        │
         │      └────────┬───────┘ └──────┬──────┘        │
         │               │               │                │
         └───────────────┼───────────────┼────────────────┘
                         │               │
                  ┌──────▼───────────────▼──────┐
                  │         MongoDB             │
                  │  Collections: users,        │
                  │  sessions, restaurants,      │
                  │  reviews, favourites,        │
                  │  user_preferences,           │
                  │  restaurant_photos,          │
                  │  restaurant_claims           │
                  └─────────────────────────────┘
```

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18, Redux Toolkit, React Router, Tailwind CSS |
| Backend | Python FastAPI (microservices) |
| Database | MongoDB 7.0 |
| Messaging | Apache Kafka (Confluent) |
| Auth | JWT + bcrypt, sessions in MongoDB |
| Containerization | Docker, Docker Compose |
| Orchestration | Kubernetes |
| Cloud | AWS (EKS/EC2) |
| Testing | Apache JMeter |

## Services

| Service | Port | Description |
|---------|------|-------------|
| User Service | 8001 | Authentication, user profiles, preferences, favourites |
| Restaurant Service | 8002 | Restaurant CRUD, search, photos, claims |
| Review Service | 8003 | Review CRUD with Kafka producer |
| Owner Service | 8004 | Owner dashboard and analytics |
| Review Worker | - | Kafka consumer: processes reviews, updates ratings |
| Restaurant Worker | - | Kafka consumer: logs restaurant events |
| Frontend | 3000/80 | React SPA with Redux state management |

## Prerequisites

- Docker & Docker Compose
- Node.js 18+ (for local development)
- Python 3.11+ (for local development)
- kubectl (for Kubernetes deployment)

## Quick Start (Docker Compose)

```bash
# Clone the repository
git clone <repo-url>
cd lab2

# Start all services
docker-compose up --build

# Seed the database (run once)
docker-compose exec user-service python -c "
import sys; sys.path.insert(0, '/app');
from seed_data import seed; seed()
"

# Access the application
# Frontend: http://localhost:3000
# User Service: http://localhost:8001
# Restaurant Service: http://localhost:8002
# Review Service: http://localhost:8003
# Owner Service: http://localhost:8004
```

## Local Development

### Backend (each service)

```bash
cd backend

# Install dependencies
pip install -r requirements.txt

# Start MongoDB locally
mongod --dbdir /tmp/mongodb

# Start Kafka locally (or use Docker for infra only)
docker-compose up mongodb kafka zookeeper

# Run each service
python -m user_service.main        # Port 8001
python -m restaurant_service.main  # Port 8002
python -m review_service.main      # Port 8003
python -m owner_service.main       # Port 8004

# Run workers
python -m review_worker.worker
python -m restaurant_worker.worker

# Seed data
python seed_data.py
```

### Frontend

```bash
cd frontend
npm install
npm run dev    # http://localhost:3000
```

## Kubernetes Deployment

```bash
# Create namespace
kubectl apply -f k8s/namespace.yaml

# Deploy infrastructure
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/uploads-pvc.yaml
kubectl apply -f k8s/mongodb.yaml
kubectl apply -f k8s/kafka.yaml

# Build and push Docker images (replace with your registry)
docker build -f backend/user_service/Dockerfile -t yelp-user-service:latest .
docker build -f backend/restaurant_service/Dockerfile -t yelp-restaurant-service:latest .
docker build -f backend/review_service/Dockerfile -t yelp-review-service:latest .
docker build -f backend/owner_service/Dockerfile -t yelp-owner-service:latest .
docker build -f backend/review_worker/Dockerfile -t yelp-review-worker:latest .
docker build -f backend/restaurant_worker/Dockerfile -t yelp-restaurant-worker:latest .
docker build -f frontend/Dockerfile -t yelp-frontend:latest .

# Deploy services
kubectl apply -f k8s/user-service.yaml
kubectl apply -f k8s/restaurant-service.yaml
kubectl apply -f k8s/review-service.yaml
kubectl apply -f k8s/owner-service.yaml
kubectl apply -f k8s/review-worker.yaml
kubectl apply -f k8s/restaurant-worker.yaml
kubectl apply -f k8s/frontend.yaml

# Check status
kubectl get pods -n yelp-prototype
kubectl get services -n yelp-prototype
```

## MongoDB Schema

### Collections

- **users**: `{ name, email, hashed_password, role, phone, about_me, city, state, country, ... }`
- **sessions**: `{ user_id, token, created_at, expires_at, is_active }` - Session management with expiry
- **restaurants**: `{ name, cuisine_type, city, price_range, average_rating, review_count, owner_id, ... }`
- **reviews**: `{ rating, comment, photo_url, user_id, restaurant_id, status, created_at }`
- **favourites**: `{ user_id, restaurant_id, created_at }` - Unique index on (user_id, restaurant_id)
- **user_preferences**: `{ user_id, cuisine_preferences[], preferred_locations[], dietary_needs[], ... }`
- **restaurant_photos**: `{ url, caption, restaurant_id, uploaded_by }`
- **restaurant_claims**: `{ user_id, restaurant_id, status }`

### Security

- Passwords encrypted with **bcrypt** via passlib
- Sessions stored in MongoDB with expiry timestamps
- JWT tokens validated against active sessions

## Kafka Topics

| Topic | Producer | Consumer | Description |
|-------|----------|----------|-------------|
| review.created | Review Service | Review Worker | New review submitted |
| review.updated | Review Service | Review Worker | Review edited |
| review.deleted | Review Service | Review Worker | Review removed |
| restaurant.created | Restaurant Service | Restaurant Worker | New restaurant added |
| restaurant.updated | Restaurant Service | Restaurant Worker | Restaurant details changed |
| restaurant.claimed | Restaurant Service | Restaurant Worker | Restaurant ownership claimed |
| user.created | User Service | - | New user registered |
| user.updated | User Service | - | User profile updated |

## Redux State Management

The frontend uses Redux Toolkit with 4 slices:

- **authSlice**: JWT token, user session, login/signup/logout actions
- **restaurantSlice**: Restaurant list, search results, current restaurant details
- **reviewSlice**: Restaurant reviews, user's reviews, CRUD operations
- **favouritesSlice**: User's favourite restaurants, add/remove/check status

## JMeter Performance Testing

```bash
# Run tests at different concurrency levels
jmeter -n -t jmeter/yelp-test-plan.jmx -JTHREADS=100 -l jmeter/results/100.csv
jmeter -n -t jmeter/yelp-test-plan.jmx -JTHREADS=200 -l jmeter/results/200.csv
jmeter -n -t jmeter/yelp-test-plan.jmx -JTHREADS=300 -l jmeter/results/300.csv
jmeter -n -t jmeter/yelp-test-plan.jmx -JTHREADS=400 -l jmeter/results/400.csv
jmeter -n -t jmeter/yelp-test-plan.jmx -JTHREADS=500 -l jmeter/results/500.csv
```

Tests cover: user login, restaurant search, and review submission (Kafka flow).

## Demo Accounts

| Role | Email | Password |
|------|-------|----------|
| User | alice@example.com | password123 |
| User | bob@example.com | password123 |
| Owner | charlie@example.com | password123 |
| Owner | evan@example.com | password123 |
