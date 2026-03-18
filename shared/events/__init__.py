"""Event bus abstraction for Kafka/EventBridge."""

from shared.events.base import Event, EventBus
from shared.events.kafka_bus import KafkaEventBus

__all__ = ["Event", "EventBus", "KafkaEventBus"]
