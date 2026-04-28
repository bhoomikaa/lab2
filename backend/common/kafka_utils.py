import json
import logging
from typing import Optional
from kafka import KafkaProducer, KafkaConsumer
from .config import get_settings

logger = logging.getLogger(__name__)

_producer: Optional[KafkaProducer] = None


def get_kafka_producer() -> KafkaProducer:
    global _producer
    if _producer is None:
        settings = get_settings()
        try:
            _producer = KafkaProducer(
                bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                key_serializer=lambda k: k.encode("utf-8") if k else None,
                acks="all",
                retries=3,
            )
            logger.info("Kafka producer connected")
        except Exception as e:
            logger.error(f"Failed to connect Kafka producer: {e}")
            raise
    return _producer


def publish_event(topic: str, key: str, value: dict):
    try:
        producer = get_kafka_producer()
        future = producer.send(topic, key=key, value=value)
        producer.flush(timeout=10)
        record_metadata = future.get(timeout=10)
        logger.info(f"Published to {topic}: partition={record_metadata.partition}, offset={record_metadata.offset}")
    except Exception as e:
        logger.error(f"Failed to publish to {topic}: {e}")
        raise


def create_kafka_consumer(topics: list, group_id: str, enable_auto_commit: bool = False) -> KafkaConsumer:
    settings = get_settings()
    consumer = KafkaConsumer(
        *topics,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id=group_id,
        value_deserializer=lambda m: json.loads(m.decode("utf-8")),
        key_deserializer=lambda k: k.decode("utf-8") if k else None,
        auto_offset_reset="earliest",
        enable_auto_commit=enable_auto_commit,
        max_poll_interval_ms=300000,
    )
    logger.info(f"Kafka consumer connected for topics: {topics}")
    return consumer
