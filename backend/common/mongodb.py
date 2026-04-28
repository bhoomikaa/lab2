import logging
from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import OperationFailure, ConnectionFailure
from .config import get_settings

logger = logging.getLogger(__name__)

_client: MongoClient = None
_db: Database = None


def get_mongo_client() -> MongoClient:
    global _client
    if _client is None:
        settings = get_settings()
        _client = MongoClient(settings.MONGODB_URI)
    return _client


def get_database() -> Database:
    global _db
    if _db is None:
        settings = get_settings()
        client = get_mongo_client()
        _db = client[settings.MONGODB_DB]
    return _db


def get_db():
    return get_database()


def check_mongodb_ready(timeout_seconds: int = 30) -> None:
    """Verify MongoDB connectivity at startup; raises if unavailable."""
    import time
    client = get_mongo_client()
    deadline = time.time() + timeout_seconds
    last_error = None
    while time.time() < deadline:
        try:
            client.admin.command("ping")
            logger.info("MongoDB connectivity verified")
            return
        except (ConnectionFailure, OperationFailure) as e:
            last_error = e
            logger.warning(f"MongoDB not ready yet: {e} — retrying…")
            time.sleep(2)
    raise RuntimeError(f"MongoDB unavailable after {timeout_seconds}s: {last_error}")


def init_collections():
    check_mongodb_ready()
    db = get_database()
    # Create indexes
    db.users.create_index("email", unique=True)
    db.sessions.create_index("token", unique=True)

    # Ensure sessions.expires_at is a TTL index (drop old non-TTL version if it exists)
    try:
        existing_indexes = {idx["name"]: idx for idx in db.sessions.list_indexes()}
        if "expires_at_1" in existing_indexes and "expireAfterSeconds" not in existing_indexes["expires_at_1"]:
            db.sessions.drop_index("expires_at_1")
    except OperationFailure as e:
        logger.info(f"sessions.expires_at_1 drop skipped (already gone or concurrent): {e}")
    try:
        db.sessions.create_index("expires_at", expireAfterSeconds=0)  # TTL — MongoDB auto-removes expired sessions
    except OperationFailure as e:
        logger.info(f"sessions TTL index already exists with correct options: {e}")
    db.restaurants.create_index("name")
    db.restaurants.create_index("cuisine_type")
    db.restaurants.create_index("city")
    db.restaurants.create_index("zip_code")
    db.restaurants.create_index("name_lower")      # denormalized by restaurant-worker
    db.restaurants.create_index("cuisine_lower")   # denormalized by restaurant-worker
    db.reviews.create_index([("user_id", 1), ("restaurant_id", 1)], unique=True)
    db.favourites.create_index([("user_id", 1), ("restaurant_id", 1)], unique=True)
    db.user_preferences.create_index("user_id", unique=True)
    db.restaurant_photos.create_index("restaurant_id")
    db.restaurant_claims.create_index("restaurant_id")
    db.review_requests.create_index("status")
    db.review_requests.create_index([("user_id", 1), ("restaurant_id", 1), ("status", 1)])
    db.restaurant_claims.create_index([("user_id", 1), ("restaurant_id", 1)], unique=True)
    db.activity_logs.create_index("type")
    db.activity_logs.create_index("restaurant_id")
    db.viewing_history.create_index([("user_id", 1), ("restaurant_id", 1)], unique=True)
    db.viewing_history.create_index([("user_id", 1), ("viewed_at", -1)])
