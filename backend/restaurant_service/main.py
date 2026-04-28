import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import uuid
import aiofiles
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from bson import ObjectId
from bson.errors import InvalidId
from typing import Optional, List

from common.config import get_settings
from common.mongodb import get_database, init_collections
from common.auth import get_current_user, get_optional_user
from common.schemas import (
    RestaurantCreate, RestaurantUpdate, RestaurantResponse,
    RestaurantListResponse, RestaurantPhotoResponse,
)
from common.kafka_utils import publish_event

import logging
logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_collections()
    yield


app = FastAPI(title="Restaurant Service", redirect_slashes=False, lifespan=lifespan)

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
os.makedirs(os.path.join(settings.UPLOAD_DIR, "restaurants"), exist_ok=True)

if os.path.exists(settings.UPLOAD_DIR):
    app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")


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


def _validate_object_id(id_str: str, label: str = "id") -> ObjectId:
    try:
        return ObjectId(id_str)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail=f"Invalid {label}: '{id_str}'")


def _restaurant_response(r: dict) -> dict:
    db = get_database()
    photos = list(db.restaurant_photos.find({"restaurant_id": str(r["_id"])}))
    photo_list = [{"id": str(p["_id"]), "url": p["url"], "caption": p.get("caption"), "created_at": p.get("created_at")} for p in photos]
    return {
        "id": str(r["_id"]),
        "name": r.get("name", ""),
        "cuisine_type": r.get("cuisine_type", ""),
        "city": r.get("city", ""),
        "description": r.get("description"),
        "address": r.get("address"),
        "state": r.get("state"),
        "zip_code": r.get("zip_code"),
        "country": r.get("country"),
        "phone": r.get("phone"),
        "email": r.get("email"),
        "website": r.get("website"),
        "price_range": r.get("price_range"),
        "hours_of_operation": r.get("hours_of_operation"),
        "amenities": r.get("amenities"),
        "average_rating": r.get("average_rating", 0.0),
        "review_count": r.get("review_count", 0),
        "is_claimed": r.get("is_claimed", False),
        "owner_id": r.get("owner_id"),
        "created_by": r.get("created_by"),
        "latitude": r.get("latitude"),
        "longitude": r.get("longitude"),
        "photos": photo_list,
        "created_at": r.get("created_at"),
    }


@app.post("/api/restaurants", response_model=RestaurantResponse, status_code=201)
def create_restaurant(data: RestaurantCreate, current_user: dict = Depends(get_current_user)):
    db = get_database()
    doc = data.model_dump()
    doc["average_rating"] = 0.0
    doc["review_count"] = 0
    doc["is_claimed"] = current_user.get("role") == "owner"
    doc["owner_id"] = str(current_user["_id"]) if current_user.get("role") == "owner" else None
    doc["created_by"] = str(current_user["_id"])
    doc["created_at"] = datetime.now(timezone.utc)
    doc["updated_at"] = datetime.now(timezone.utc)

    result = db.restaurants.insert_one(doc)
    doc["_id"] = result.inserted_id

    try:
        publish_event("restaurant.created", str(result.inserted_id), {
            "restaurant_id": str(result.inserted_id),
            "name": data.name,
            "cuisine_type": data.cuisine_type,
            "city": data.city,
            "created_by": str(current_user["_id"]),
        })
    except Exception as e:
        logger.warning(f"Failed to publish restaurant.created event: {e}")

    return RestaurantResponse(**_restaurant_response(doc))


@app.get("/api/restaurants", response_model=RestaurantListResponse)
def search_restaurants(
    q: Optional[str] = None,
    cuisine: Optional[str] = None,
    city: Optional[str] = None,
    zip_code: Optional[str] = None,
    price_range: Optional[str] = None,
    sort_by: str = "rating",
    page: int = Query(1, ge=1),
    per_page: int = Query(12, ge=1, le=50),
):
    db = get_database()

    # Build filter clauses separately then combine with $and
    clauses = []

    if q:
        regex = {"$regex": q, "$options": "i"}
        clauses.append({"$or": [
            {"name": regex},
            {"cuisine_type": regex},
            {"description": regex},
            {"city": regex},
            {"amenities": regex},
        ]})

    if cuisine:
        clauses.append({"cuisine_type": {"$regex": cuisine, "$options": "i"}})

    if city:
        clauses.append({"$or": [
            {"city": {"$regex": city, "$options": "i"}},
            {"zip_code": city},
        ]})

    if zip_code:
        clauses.append({"zip_code": zip_code})

    if price_range:
        clauses.append({"price_range": price_range})

    query = {"$and": clauses} if len(clauses) > 1 else (clauses[0] if clauses else {})

    sort_map = {
        "rating": [("average_rating", -1)],
        "review_count": [("review_count", -1)],
        "name": [("name", 1)],
        "price": [("price_range", 1)],
    }
    sort_order = sort_map.get(sort_by, [("average_rating", -1)])

    total = db.restaurants.count_documents(query)
    skip = (page - 1) * per_page
    restaurants = list(db.restaurants.find(query).sort(sort_order).skip(skip).limit(per_page))

    return RestaurantListResponse(
        restaurants=[RestaurantResponse(**_restaurant_response(r)) for r in restaurants],
        total=total,
        page=page,
        per_page=per_page,
    )


@app.get("/api/restaurants/owner/my-restaurants")
def get_owner_restaurants(current_user: dict = Depends(get_current_user)):
    db = get_database()
    uid = str(current_user["_id"])
    restaurants = list(db.restaurants.find({"$or": [{"owner_id": uid}, {"created_by": uid}]}))
    return [RestaurantResponse(**_restaurant_response(r)) for r in restaurants]


@app.get("/api/restaurants/{restaurant_id}", response_model=RestaurantResponse)
def get_restaurant(restaurant_id: str):
    db = get_database()
    oid = _validate_object_id(restaurant_id, "restaurant_id")
    r = db.restaurants.find_one({"_id": oid})
    if not r:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return RestaurantResponse(**_restaurant_response(r))


@app.put("/api/restaurants/{restaurant_id}", response_model=RestaurantResponse)
def update_restaurant(restaurant_id: str, data: RestaurantUpdate, current_user: dict = Depends(get_current_user)):
    db = get_database()
    oid = _validate_object_id(restaurant_id, "restaurant_id")
    r = db.restaurants.find_one({"_id": oid})
    if not r:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    uid = str(current_user["_id"])
    if r.get("owner_id") != uid and r.get("created_by") != uid:
        raise HTTPException(status_code=403, detail="Not authorized")

    update_data = {k: v for k, v in data.model_dump().items() if v is not None}
    if update_data:
        update_data["updated_at"] = datetime.now(timezone.utc)
        db.restaurants.update_one({"_id": oid}, {"$set": update_data})
        try:
            publish_event("restaurant.updated", restaurant_id, {
                "restaurant_id": restaurant_id,
                **update_data,
            })
        except Exception as e:
            logger.warning(f"Failed to publish restaurant.updated event: {e}")

    r = db.restaurants.find_one({"_id": oid})
    return RestaurantResponse(**_restaurant_response(r))


@app.delete("/api/restaurants/{restaurant_id}")
def delete_restaurant(restaurant_id: str, current_user: dict = Depends(get_current_user)):
    db = get_database()
    oid = _validate_object_id(restaurant_id, "restaurant_id")
    r = db.restaurants.find_one({"_id": oid})
    if not r:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    uid = str(current_user["_id"])
    if r.get("owner_id") != uid and r.get("created_by") != uid:
        raise HTTPException(status_code=403, detail="Not authorized")

    # Delete restaurant photo files
    for photo in db.restaurant_photos.find({"restaurant_id": restaurant_id}):
        _delete_upload_file(photo.get("url"))

    # Delete review photo files for reviews belonging to this restaurant
    for review in db.reviews.find({"restaurant_id": restaurant_id, "photo_url": {"$ne": None}}):
        _delete_upload_file(review.get("photo_url"))

    # Remove all associated records completely
    db.restaurants.delete_one({"_id": oid})
    db.reviews.delete_many({"restaurant_id": restaurant_id})
    db.favourites.delete_many({"restaurant_id": restaurant_id})
    db.restaurant_photos.delete_many({"restaurant_id": restaurant_id})
    db.restaurant_claims.delete_many({"restaurant_id": restaurant_id})
    db.activity_logs.delete_many({"restaurant_id": restaurant_id})
    db.viewing_history.delete_many({"restaurant_id": restaurant_id})
    db.review_requests.delete_many({"restaurant_id": restaurant_id})
    return {"message": "Restaurant deleted"}


@app.post("/api/restaurants/{restaurant_id}/photos")
async def upload_restaurant_photo(
    restaurant_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    db = get_database()
    oid = _validate_object_id(restaurant_id, "restaurant_id")
    r = db.restaurants.find_one({"_id": oid})
    if not r:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    # Only the owner or creator of the restaurant can upload photos
    uid = str(current_user["_id"])
    if r.get("owner_id") != uid and r.get("created_by") != uid:
        raise HTTPException(status_code=403, detail="Not authorized to upload photos for this restaurant")

    if file.content_type not in ["image/jpeg", "image/png", "image/gif", "image/webp"]:
        raise HTTPException(status_code=400, detail="Invalid file type")

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 5 MB)")

    ext = file.filename.split(".")[-1] if "." in file.filename else "jpg"
    filename = f"{uuid.uuid4()}.{ext}"
    filepath = os.path.join(settings.UPLOAD_DIR, "restaurants", filename)
    async with aiofiles.open(filepath, "wb") as f:
        await f.write(content)

    url = f"/uploads/restaurants/{filename}"
    photo_doc = {
        "url": url,
        "caption": None,
        "restaurant_id": restaurant_id,
        "uploaded_by": str(current_user["_id"]),
        "created_at": datetime.now(timezone.utc),
    }
    result = db.restaurant_photos.insert_one(photo_doc)

    all_photos = db.restaurant_photos.count_documents({"restaurant_id": restaurant_id})
    if all_photos > 5:
        oldest = list(db.restaurant_photos.find(
            {"restaurant_id": restaurant_id}
        ).sort("created_at", 1).limit(all_photos - 5))
        for old in oldest:
            _delete_upload_file(old.get("url"))
            db.restaurant_photos.delete_one({"_id": old["_id"]})

    return {"id": str(result.inserted_id), "url": url}


@app.post("/api/restaurants/{restaurant_id}/claim")
def claim_restaurant(restaurant_id: str, current_user: dict = Depends(get_current_user)):
    db = get_database()
    oid = _validate_object_id(restaurant_id, "restaurant_id")

    # Verify restaurant exists first
    r = db.restaurants.find_one({"_id": oid})
    if not r:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    uid = str(current_user["_id"])

    # Atomic conditional update: only succeeds if is_claimed is still False.
    # This prevents two concurrent callers both passing a read check and both claiming.
    result = db.restaurants.update_one(
        {"_id": oid, "is_claimed": False},
        {"$set": {"is_claimed": True, "owner_id": uid, "updated_at": datetime.now(timezone.utc)}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=400, detail="Restaurant is already claimed")

    # Record claim history (use upsert to tolerate any retry)
    db.restaurant_claims.update_one(
        {"user_id": uid, "restaurant_id": restaurant_id},
        {"$set": {"status": "approved", "updated_at": datetime.now(timezone.utc)},
         "$setOnInsert": {"created_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
    db.users.update_one({"_id": current_user["_id"]}, {"$set": {"role": "owner"}})

    # Kafka event is a notification only — ownership is already committed above
    try:
        publish_event("restaurant.claimed", restaurant_id, {
            "restaurant_id": restaurant_id,
            "user_id": uid,
        })
    except Exception as e:
        logger.warning(f"Failed to publish restaurant.claimed event: {e}")

    return {"message": "Restaurant claimed successfully"}


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "restaurant-service"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
