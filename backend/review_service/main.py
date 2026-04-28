import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional, List
import uuid
import aiofiles
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from bson import ObjectId
from bson.errors import InvalidId

from common.config import get_settings
from common.mongodb import get_database, init_collections
from common.auth import get_current_user
from common.schemas import ReviewCreate, ReviewUpdate, ReviewResponse
from pymongo.errors import DuplicateKeyError
from common.kafka_utils import publish_event

import logging
logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_collections()
    yield


app = FastAPI(title="Review API Service (Producer)", redirect_slashes=False, lifespan=lifespan)

settings = get_settings()
_allowed_origins = [o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "reviews"), exist_ok=True)

if os.path.exists(settings.UPLOAD_DIR):
    app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")


def _validate_object_id(id_str: str, label: str = "id") -> ObjectId:
    try:
        return ObjectId(id_str)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail=f"Invalid {label}: '{id_str}'")


def _review_response(review: dict) -> dict:
    db = get_database()
    user = None
    restaurant = None
    if review.get("user_id"):
        try:
            user = db.users.find_one({"_id": ObjectId(review["user_id"])})
        except (InvalidId, TypeError) as e:
            logger.warning(f"Could not resolve user {review.get('user_id')} for review response: {e}")
    if review.get("restaurant_id"):
        try:
            restaurant = db.restaurants.find_one({"_id": ObjectId(review["restaurant_id"])})
        except (InvalidId, TypeError) as e:
            logger.warning(f"Could not resolve restaurant {review.get('restaurant_id')} for review response: {e}")
    return {
        "id": str(review["_id"]),
        "rating": review.get("rating", 0),
        "comment": review.get("comment"),
        "photo_url": review.get("photo_url"),
        "user_id": review.get("user_id", ""),
        "restaurant_id": review.get("restaurant_id", ""),
        "user_name": user.get("name") if user else None,
        "user_profile_picture": user.get("profile_picture") if user else None,
        "restaurant_name": restaurant.get("name") if restaurant else None,
        "status": review.get("status", "pending"),
        "created_at": review.get("created_at"),
        "updated_at": review.get("updated_at"),
    }


@app.post("/api/reviews", response_model=ReviewResponse, status_code=201)
def create_review(data: ReviewCreate, current_user: dict = Depends(get_current_user)):
    """
    Producer endpoint: validates input, stores a pending request stub,
    then publishes review.created to Kafka. The Review Worker consumes
    the event, creates the real review document, and updates aggregates.
    Falls back to synchronous insert if Kafka is unavailable.
    """
    db = get_database()
    restaurant_oid = _validate_object_id(data.restaurant_id, "restaurant_id")
    restaurant = db.restaurants.find_one({"_id": restaurant_oid})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    uid = str(current_user["_id"])

    # Block if a completed review already exists
    existing = db.reviews.find_one({"user_id": uid, "restaurant_id": data.restaurant_id})
    if existing:
        raise HTTPException(status_code=400, detail="You have already reviewed this restaurant")

    # Block duplicate pending submissions (race condition guard)
    pending = db.review_requests.find_one({
        "user_id": uid,
        "restaurant_id": data.restaurant_id,
        "status": "pending",
    })
    if pending:
        raise HTTPException(status_code=400, detail="A review is already being processed for this restaurant")

    if data.rating < 1 or data.rating > 5:
        raise HTTPException(status_code=400, detail="Rating must be between 1 and 5")

    now = datetime.now(timezone.utc)
    pending_doc = {
        "rating": data.rating,
        "comment": data.comment,
        "photo_url": None,
        "user_id": uid,
        "restaurant_id": data.restaurant_id,
        "status": "pending",
        "created_at": now,
        "updated_at": now,
    }
    result = db.review_requests.insert_one(pending_doc)
    pending_doc["_id"] = result.inserted_id

    try:
        publish_event("review.created", str(result.inserted_id), {
            "request_id": str(result.inserted_id),
            "rating": data.rating,
            "comment": data.comment,
            "user_id": uid,
            "restaurant_id": data.restaurant_id,
            "created_at": now.isoformat(),
        })
    except Exception as e:
        logger.warning(f"Kafka unavailable, falling back to sync insert: {e}")
        review_doc = {
            "rating": data.rating,
            "comment": data.comment,
            "photo_url": None,
            "user_id": uid,
            "restaurant_id": data.restaurant_id,
            "status": "completed",
            "created_at": now,
            "updated_at": now,
        }
        try:
            review_result = db.reviews.insert_one(review_doc)
            review_doc["_id"] = review_result.inserted_id
        except DuplicateKeyError:
            # Another request raced ahead — fetch the existing review
            existing = db.reviews.find_one({"user_id": uid, "restaurant_id": data.restaurant_id})
            if not existing:
                raise HTTPException(status_code=500, detail="Review creation conflict — please try again")
            review_doc = existing
        db.review_requests.update_one(
            {"_id": result.inserted_id},
            {"$set": {"status": "completed", "review_id": str(review_doc["_id"])}},
        )
        _update_restaurant_rating(data.restaurant_id)
        return ReviewResponse(**_review_response(review_doc))

    return ReviewResponse(**{
        "id": str(result.inserted_id),
        "rating": data.rating,
        "comment": data.comment,
        "photo_url": None,
        "user_id": uid,
        "restaurant_id": data.restaurant_id,
        "user_name": current_user.get("name"),
        "user_profile_picture": current_user.get("profile_picture"),
        "restaurant_name": restaurant.get("name"),
        "status": "pending",
        "created_at": now,
        "updated_at": now,
    })


@app.get("/api/reviews/status/{request_id}")
def get_review_status(request_id: str, current_user: dict = Depends(get_current_user)):
    """Poll endpoint — authenticated; scoped to the requesting user."""
    db = get_database()
    oid = _validate_object_id(request_id, "request_id")
    request = db.review_requests.find_one({"_id": oid})
    if not request:
        raise HTTPException(status_code=404, detail="Review request not found")

    # Ensure the request belongs to the current user
    if request.get("user_id") != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")

    status = request.get("status", "pending")
    review_id = request.get("review_id")

    result = {"request_id": request_id, "status": status}
    if review_id:
        result["review_id"] = review_id
        try:
            review = db.reviews.find_one({"_id": ObjectId(review_id)})
            if review:
                result["review"] = _review_response(review)
        except Exception as e:
            logger.warning(f"Could not fetch review {review_id}: {e}")
    return result


@app.get("/api/reviews/restaurant/{restaurant_id}", response_model=List[ReviewResponse])
def get_restaurant_reviews(restaurant_id: str):
    db = get_database()
    reviews = list(db.reviews.find({"restaurant_id": restaurant_id}).sort("created_at", -1))
    return [ReviewResponse(**_review_response(r)) for r in reviews]


@app.get("/api/reviews/user/me", response_model=List[ReviewResponse])
def get_my_reviews(current_user: dict = Depends(get_current_user)):
    db = get_database()
    reviews = list(db.reviews.find({"user_id": str(current_user["_id"])}).sort("created_at", -1))
    return [ReviewResponse(**_review_response(r)) for r in reviews]


@app.put("/api/reviews/{review_id}", response_model=ReviewResponse)
def update_review(review_id: str, data: ReviewUpdate, current_user: dict = Depends(get_current_user)):
    """
    Synchronous update: applies changes to the review immediately and returns
    the updated document. Publishes review.updated to Kafka as a notification
    event only (for audit/analytics) — the state transition is already done.
    """
    db = get_database()
    oid = _validate_object_id(review_id, "review_id")
    review = db.reviews.find_one({"_id": oid})
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    if review["user_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")

    update_fields = {}
    if data.rating is not None:
        update_fields["rating"] = data.rating
    if data.comment is not None:
        update_fields["comment"] = data.comment

    if not update_fields:
        return ReviewResponse(**_review_response(review))

    update_fields["status"] = "completed"
    update_fields["updated_at"] = datetime.now(timezone.utc)
    db.reviews.update_one({"_id": oid}, {"$set": update_fields})
    _update_restaurant_rating(review["restaurant_id"])

    # Kafka event is notification-only — state already committed above
    try:
        publish_event("review.updated", review_id, {
            "review_id": review_id,
            "restaurant_id": review["restaurant_id"],
            "rating": update_fields.get("rating", review["rating"]),
            "comment": update_fields.get("comment", review.get("comment")),
            "updated_at": update_fields["updated_at"].isoformat(),
        })
    except Exception as e:
        logger.warning(f"Failed to publish review.updated notification: {e}")

    review = db.reviews.find_one({"_id": oid})
    return ReviewResponse(**_review_response(review))


@app.delete("/api/reviews/{review_id}")
def delete_review(review_id: str, current_user: dict = Depends(get_current_user)):
    """
    Synchronous delete: removes the review immediately and updates the restaurant
    rating. Publishes review.deleted to Kafka as a notification event only.
    """
    db = get_database()
    oid = _validate_object_id(review_id, "review_id")
    review = db.reviews.find_one({"_id": oid})
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    if review["user_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")

    restaurant_id = review["restaurant_id"]
    photo_url = review.get("photo_url")

    # Delete the review document and recalculate rating synchronously
    db.reviews.delete_one({"_id": oid})
    _update_restaurant_rating(restaurant_id)

    # Clean up associated photo file if one exists
    if photo_url:
        _delete_upload_file(photo_url)

    # Kafka event is notification-only — deletion already committed above
    try:
        publish_event("review.deleted", review_id, {
            "review_id": review_id,
            "restaurant_id": restaurant_id,
            "user_id": str(current_user["_id"]),
        })
    except Exception as e:
        logger.warning(f"Failed to publish review.deleted notification: {e}")

    return {"message": "Review deleted successfully"}


@app.post("/api/reviews/{review_id}/photo")
async def upload_review_photo(
    review_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    db = get_database()
    oid = _validate_object_id(review_id, "review_id")
    review = db.reviews.find_one({"_id": oid})
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    if review["user_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")
    if file.content_type not in ["image/jpeg", "image/png", "image/gif", "image/webp"]:
        raise HTTPException(status_code=400, detail="Invalid file type")

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 5 MB)")

    ext = file.filename.split(".")[-1] if "." in file.filename else "jpg"
    filename = f"{uuid.uuid4()}.{ext}"
    filepath = os.path.join(settings.UPLOAD_DIR, "reviews", filename)
    async with aiofiles.open(filepath, "wb") as f:
        await f.write(content)

    url = f"/uploads/reviews/{filename}"
    # Delete old photo file if one existed
    old_url = review.get("photo_url")
    db.reviews.update_one({"_id": oid}, {"$set": {"photo_url": url}})
    if old_url:
        _delete_upload_file(old_url)
    return {"photo_url": url}


def _delete_upload_file(url: str):
    """Delete a file from the upload directory given its /uploads/... URL."""
    if not url:
        return
    try:
        relative = url.lstrip("/")
        abs_path = os.path.join(settings.UPLOAD_DIR, *relative.split("/")[1:])
        if os.path.exists(abs_path):
            os.remove(abs_path)
            logger.info(f"Deleted upload file: {abs_path}")
    except OSError as e:
        logger.warning(f"Could not delete upload file {url}: {e}")


def _update_restaurant_rating(restaurant_id: str):
    db = get_database()
    try:
        pipeline = [
            {"$match": {"restaurant_id": restaurant_id}},
            {"$group": {"_id": None, "avg_rating": {"$avg": "$rating"}, "count": {"$sum": 1}}},
        ]
        result = list(db.reviews.aggregate(pipeline))
        if result:
            db.restaurants.update_one(
                {"_id": ObjectId(restaurant_id)},
                {"$set": {"average_rating": round(result[0]["avg_rating"], 2), "review_count": result[0]["count"]}},
            )
        else:
            db.restaurants.update_one(
                {"_id": ObjectId(restaurant_id)},
                {"$set": {"average_rating": 0.0, "review_count": 0}},
            )
    except Exception as e:
        logger.error(f"Failed to update restaurant rating for {restaurant_id}: {e}")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "review-api-service"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8003)
