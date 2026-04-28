import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from bson import ObjectId
from bson.errors import InvalidId

from common.config import get_settings
from common.mongodb import get_database, init_collections
from common.auth import get_current_user
from common.schemas import RestaurantResponse, RestaurantPhotoResponse

import logging
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_collections()
    yield


settings = get_settings()
_allowed_origins = [o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()]

app = FastAPI(title="Owner Service", redirect_slashes=False, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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


def _require_owner(current_user: dict):
    """Raise 403 if the authenticated user is not an owner."""
    if current_user.get("role") != "owner":
        raise HTTPException(status_code=403, detail="Owner access required")


@app.get("/api/owner/dashboard")
def get_dashboard(current_user: dict = Depends(get_current_user)):
    _require_owner(current_user)
    db = get_database()
    uid = str(current_user["_id"])

    restaurants = list(db.restaurants.find({"$or": [{"owner_id": uid}, {"created_by": uid}]}))
    if not restaurants:
        return {
            "total_restaurants": 0,
            "total_reviews": 0,
            "average_rating": 0,
            "restaurants": [],
            "recent_reviews": [],
            "rating_distribution": {"5": 0, "4": 0, "3": 0, "2": 0, "1": 0},
        }

    restaurant_ids = [str(r["_id"]) for r in restaurants]

    # Use aggregation pipeline instead of loading all reviews into Python
    pipeline = [
        {"$match": {"restaurant_id": {"$in": restaurant_ids}}},
        {"$sort": {"created_at": -1}},
        {"$facet": {
            "all": [{"$group": {"_id": None, "avg": {"$avg": "$rating"}, "count": {"$sum": 1}}}],
            "distribution": [{"$group": {"_id": {"$toString": {"$floor": "$rating"}}, "count": {"$sum": 1}}}],
            "recent": [{"$limit": 10}],
        }},
    ]
    agg = list(db.reviews.aggregate(pipeline))
    facet = agg[0] if agg else {}

    summary = facet.get("all", [{}])[0]
    total_reviews = summary.get("count", 0)
    avg_rating = summary.get("avg", 0) or 0

    rating_dist = {"5": 0, "4": 0, "3": 0, "2": 0, "1": 0}
    for item in facet.get("distribution", []):
        key = str(item["_id"])
        if key in rating_dist:
            rating_dist[key] = item["count"]

    recent_reviews = []
    for review in facet.get("recent", []):
        user = None
        restaurant = None
        if review.get("user_id"):
            try:
                user = db.users.find_one({"_id": ObjectId(review["user_id"])})
            except (InvalidId, TypeError) as e:
                logger.warning(f"Could not resolve user {review.get('user_id')} in dashboard: {e}")
        if review.get("restaurant_id"):
            try:
                restaurant = db.restaurants.find_one({"_id": ObjectId(review["restaurant_id"])})
            except (InvalidId, TypeError) as e:
                logger.warning(f"Could not resolve restaurant {review.get('restaurant_id')} in dashboard: {e}")
        recent_reviews.append({
            "id": str(review["_id"]),
            "rating": review["rating"],
            "comment": review.get("comment"),
            "user_name": user.get("name") if user else "Unknown",
            "restaurant_name": restaurant.get("name") if restaurant else "Unknown",
            "created_at": review.get("created_at"),
        })

    return {
        "total_restaurants": len(restaurants),
        "total_reviews": total_reviews,
        "average_rating": round(avg_rating, 2),
        "restaurants": [RestaurantResponse(**_restaurant_response(r)) for r in restaurants],
        "recent_reviews": recent_reviews,
        "rating_distribution": rating_dist,
    }


@app.get("/api/owner/restaurants/{restaurant_id}/reviews")
def get_restaurant_reviews(restaurant_id: str, current_user: dict = Depends(get_current_user)):
    _require_owner(current_user)
    db = get_database()
    oid = _validate_object_id(restaurant_id, "restaurant_id")
    uid = str(current_user["_id"])
    r = db.restaurants.find_one({"_id": oid})
    if not r:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    if r.get("owner_id") != uid and r.get("created_by") != uid:
        raise HTTPException(status_code=403, detail="Not authorized")

    reviews = list(db.reviews.find({"restaurant_id": restaurant_id}).sort("created_at", -1))
    result = []
    for review in reviews:
        user = None
        if review.get("user_id"):
            try:
                user = db.users.find_one({"_id": ObjectId(review["user_id"])})
            except (InvalidId, TypeError) as e:
                logger.warning(f"Could not resolve user {review.get('user_id')} for review list: {e}")
        result.append({
            "id": str(review["_id"]),
            "rating": review["rating"],
            "comment": review.get("comment"),
            "photo_url": review.get("photo_url"),
            "user_id": review.get("user_id"),
            "restaurant_id": review.get("restaurant_id"),
            "user_name": user.get("name") if user else "Unknown",
            "user_profile_picture": user.get("profile_picture") if user else None,
            "created_at": review.get("created_at"),
            "updated_at": review.get("updated_at"),
        })
    return result


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "owner-service"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8004)
