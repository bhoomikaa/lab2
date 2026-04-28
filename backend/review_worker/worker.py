import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import logging
import time
from datetime import datetime, timezone
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from common.mongodb import get_database, init_collections
from common.kafka_utils import create_kafka_consumer

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("review-worker")


def update_restaurant_rating(restaurant_id: str):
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
        logger.info(f"Updated rating for restaurant {restaurant_id}")
    except Exception as e:
        logger.error(f"Failed to update rating for restaurant {restaurant_id}: {e}")


def handle_review_created(data: dict):
    """
    Consumer handler: receives the review event from Kafka and performs the
    actual INSERT into the reviews collection. The API service only stored a
    pending stub in review_requests — this worker owns the real persistence.
    """
    db = get_database()
    request_id = data.get("request_id")
    restaurant_id = data.get("restaurant_id")
    user_id = data.get("user_id")
    logger.info(f"Processing review.created: request_id={request_id}")

    # Check if already processed (idempotency)
    existing = db.reviews.find_one({"user_id": user_id, "restaurant_id": restaurant_id})
    if existing:
        logger.warning(f"Review already exists for user {user_id} on restaurant {restaurant_id}, marking completed")
        if request_id:
            try:
                db.review_requests.update_one(
                    {"_id": ObjectId(request_id)},
                    {"$set": {"status": "completed", "review_id": str(existing["_id"])}},
                )
            except Exception as e:
                logger.error(f"Failed to update review_request {request_id}: {e}")
        return

    review_doc = {
        "rating": data.get("rating"),
        "comment": data.get("comment"),
        "photo_url": None,
        "user_id": user_id,
        "restaurant_id": restaurant_id,
        "status": "completed",
        "created_at": datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }

    review_id = None
    try:
        result = db.reviews.insert_one(review_doc)
        review_id = str(result.inserted_id)
        logger.info(f"Inserted review {review_id} into reviews collection")
    except DuplicateKeyError:
        existing = db.reviews.find_one({"user_id": user_id, "restaurant_id": restaurant_id})
        review_id = str(existing["_id"]) if existing else None
        logger.warning(f"Duplicate key on insert for user {user_id} / restaurant {restaurant_id}, using existing {review_id}")
    except Exception as e:
        logger.error(f"Failed to insert review for request {request_id}: {e}")
        if request_id:
            try:
                db.review_requests.update_one(
                    {"_id": ObjectId(request_id)},
                    {"$set": {"status": "failed", "error": str(e)}},
                )
            except Exception as inner:
                logger.error(f"Failed to mark review_request {request_id} as failed: {inner}")
        return  # Do not proceed further

    if request_id and review_id:
        try:
            db.review_requests.update_one(
                {"_id": ObjectId(request_id)},
                {"$set": {"status": "completed", "review_id": review_id}},
            )
        except Exception as e:
            logger.error(f"Failed to update review_request {request_id}: {e}")

    if restaurant_id:
        update_restaurant_rating(restaurant_id)

    logger.info(f"Review request {request_id} completed — review {review_id} created")


def handle_review_updated(data: dict):
    """
    Notification-only: review.updated is a side-effect event from the API,
    which already applied the update synchronously. This handler writes an
    audit log only — do NOT mutate the review document again.
    """
    db = get_database()
    review_id = data.get("review_id")
    logger.info(f"Received review.updated notification for {review_id} — writing audit log")
    try:
        db.activity_logs.insert_one({
            "type": "review_updated",
            "review_id": review_id,
            "restaurant_id": data.get("restaurant_id"),
            "timestamp": datetime.now(timezone.utc),
        })
    except Exception as e:
        logger.error(f"Failed to write review.updated audit log for {review_id}: {e}")


def handle_review_deleted(data: dict):
    """
    Notification-only: review.deleted is a side-effect event from the API,
    which already deleted the document synchronously. This handler writes an
    audit log only — do NOT delete the review document again.
    """
    db = get_database()
    review_id = data.get("review_id")
    logger.info(f"Received review.deleted notification for {review_id} — writing audit log")
    try:
        db.activity_logs.insert_one({
            "type": "review_deleted",
            "review_id": review_id,
            "restaurant_id": data.get("restaurant_id"),
            "user_id": data.get("user_id"),
            "timestamp": datetime.now(timezone.utc),
        })
    except Exception as e:
        logger.error(f"Failed to write review.deleted audit log for {review_id}: {e}")


def main():
    logger.info("Review Worker starting...")
    init_collections()

    topics = ["review.created", "review.updated", "review.deleted"]

    while True:
        try:
            # Manual commit for stronger exactly-once processing guarantees
            consumer = create_kafka_consumer(topics, group_id="review-worker-group", enable_auto_commit=False)
            logger.info(f"Listening on topics: {topics}")

            for message in consumer:
                topic = message.topic
                data = message.value
                logger.info(f"Received message on {topic}: key={message.key}")

                try:
                    if topic == "review.created":
                        handle_review_created(data)
                    elif topic == "review.updated":
                        handle_review_updated(data)
                    elif topic == "review.deleted":
                        handle_review_deleted(data)
                    # Commit offset only after successful processing
                    consumer.commit()
                except Exception as e:
                    logger.error(f"Error processing message on {topic}: {e}", exc_info=True)
                    # Don't commit — message will be redelivered on restart

        except Exception as e:
            logger.error(f"Consumer connection error: {e}")
            logger.info("Retrying in 5 seconds...")
            time.sleep(5)


if __name__ == "__main__":
    main()
