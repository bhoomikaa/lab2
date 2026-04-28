import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import logging
import time
from datetime import datetime, timezone
from bson import ObjectId
from common.mongodb import get_database, init_collections
from common.kafka_utils import create_kafka_consumer

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("restaurant-worker")


def handle_restaurant_created(data: dict):
    """
    Consumer handler: denormalizes restaurant data for search optimization
    and logs the creation event for analytics.
    """
    db = get_database()
    restaurant_id = data.get("restaurant_id")
    logger.info(f"Processing restaurant.created: {restaurant_id}")

    # Ensure search-friendly fields are indexed and normalized
    restaurant = db.restaurants.find_one({"_id": ObjectId(restaurant_id)})
    if restaurant:
        # Denormalize: store lowercase name and cuisine for faster text search
        db.restaurants.update_one(
            {"_id": ObjectId(restaurant_id)},
            {"$set": {
                "name_lower": restaurant.get("name", "").lower(),
                "cuisine_lower": restaurant.get("cuisine_type", "").lower(),
                "average_rating": restaurant.get("average_rating", 0.0),
                "review_count": restaurant.get("review_count", 0),
            }},
        )

    # Log activity for analytics
    db.activity_logs.insert_one({
        "type": "restaurant_created",
        "restaurant_id": restaurant_id,
        "name": data.get("name"),
        "city": data.get("city"),
        "created_by": data.get("created_by"),
        "timestamp": datetime.now(timezone.utc),
    })
    logger.info(f"Restaurant '{data.get('name')}' created — search fields denormalized, activity logged")


def handle_restaurant_updated(data: dict):
    """
    Consumer handler: keeps denormalized search fields in sync after updates
    and logs the update event.
    """
    db = get_database()
    restaurant_id = data.get("restaurant_id")
    logger.info(f"Processing restaurant.updated: {restaurant_id}")

    restaurant = db.restaurants.find_one({"_id": ObjectId(restaurant_id)})
    if restaurant:
        # Re-denormalize search fields
        update_fields = {}
        if "name" in data:
            update_fields["name_lower"] = data["name"].lower()
        if "cuisine_type" in data:
            update_fields["cuisine_lower"] = data["cuisine_type"].lower()
        if update_fields:
            db.restaurants.update_one(
                {"_id": ObjectId(restaurant_id)},
                {"$set": update_fields},
            )

    # Log activity
    db.activity_logs.insert_one({
        "type": "restaurant_updated",
        "restaurant_id": restaurant_id,
        "updated_fields": [k for k in data.keys() if k != "restaurant_id"],
        "timestamp": datetime.now(timezone.utc),
    })
    logger.info(f"Restaurant {restaurant_id} updated — search fields synced, activity logged")


def handle_restaurant_claimed(data: dict):
    """
    Notification-only handler: ownership is already committed by the API service
    atomically. This worker only writes an audit log entry.
    Do NOT update owner_id or is_claimed here — that would double-write state.
    """
    db = get_database()
    restaurant_id = data.get("restaurant_id")
    user_id = data.get("user_id")
    logger.info(f"Received restaurant.claimed notification: {restaurant_id} by user {user_id}")

    db.activity_logs.insert_one({
        "type": "restaurant_claimed",
        "restaurant_id": restaurant_id,
        "user_id": user_id,
        "timestamp": datetime.now(timezone.utc),
    })
    logger.info(f"restaurant.claimed audit log written for restaurant {restaurant_id}")


def main():
    logger.info("Restaurant Worker starting...")
    init_collections()

    topics = ["restaurant.created", "restaurant.updated", "restaurant.claimed"]

    while True:
        try:
            consumer = create_kafka_consumer(topics, group_id="restaurant-worker-group", enable_auto_commit=False)
            logger.info(f"Listening on topics: {topics}")

            for message in consumer:
                topic = message.topic
                data = message.value
                logger.info(f"Received message on {topic}: key={message.key}")

                try:
                    if topic == "restaurant.created":
                        handle_restaurant_created(data)
                    elif topic == "restaurant.updated":
                        handle_restaurant_updated(data)
                    elif topic == "restaurant.claimed":
                        handle_restaurant_claimed(data)
                    consumer.commit()
                except Exception as e:
                    logger.error(f"Error processing message on {topic}: {e}", exc_info=True)

        except Exception as e:
            logger.error(f"Consumer connection error: {e}")
            logger.info("Retrying in 5 seconds...")
            time.sleep(5)


if __name__ == "__main__":
    main()
