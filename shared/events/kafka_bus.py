"""Kafka implementation of the event bus."""

from __future__ import annotations

import json
import logging
from typing import Callable, Dict, List, Optional

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

from shared.events.base import Event, EventBus

logger = logging.getLogger(__name__)


class KafkaEventBus(EventBus):
    """Kafka-based event bus implementation."""

    def __init__(
        self,
        bootstrap_servers: str = "localhost:9092",
        group_id: str = "transport-app",
    ):
        self.bootstrap_servers = bootstrap_servers
        self.group_id = group_id
        self.producer: Optional[AIOKafkaProducer] = None
        self.consumers: Dict[str, AIOKafkaConsumer] = {}
        self.handlers: Dict[str, List[Callable[[Event], None]]] = {}

    async def start(self) -> None:
        """Start the Kafka producer."""
        self.producer = AIOKafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        )
        await self.producer.start()
        logger.info("Kafka event bus started")

    async def stop(self) -> None:
        """Stop the Kafka producer and all consumers."""
        if self.producer:
            await self.producer.stop()

        for consumer in self.consumers.values():
            await consumer.stop()

        logger.info("Kafka event bus stopped")

    async def publish(self, topic: str, event: Event) -> None:
        """Publish an event to a Kafka topic."""
        if not self.producer:
            raise RuntimeError("Event bus not started")

        event_dict = event.model_dump(mode="json")
        await self.producer.send_and_wait(topic, event_dict)
        logger.debug(f"Published event {event.event_id} to topic {topic}")

    async def subscribe(
        self, topic: str, handler: Callable[[Event], None]
    ) -> None:
        """Subscribe to events on a Kafka topic."""
        if topic not in self.handlers:
            self.handlers[topic] = []
            # Create consumer for this topic
            consumer = AIOKafkaConsumer(
                topic,
                bootstrap_servers=self.bootstrap_servers,
                group_id=self.group_id,
                value_deserializer=lambda m: json.loads(m.decode("utf-8")),
            )
            await consumer.start()
            self.consumers[topic] = consumer
            # Start consuming in background
            # Note: In production, this should be a proper background task
            logger.info(f"Subscribed to topic {topic}")

        self.handlers[topic].append(handler)

    async def _consume_messages(self, topic: str) -> None:
        """Consume messages from a topic and call handlers."""
        consumer = self.consumers[topic]
        async for message in consumer:
            event = Event(**message.value)
            for handler in self.handlers[topic]:
                try:
                    await handler(event)
                except Exception as e:
                    logger.error(
                        f"Error handling event {event.event_id}: {e}"
                    )


# Global event bus instance
_event_bus: Optional[KafkaEventBus] = None


def get_event_bus() -> KafkaEventBus:
    """Get the global event bus instance.

    Returns:
        KafkaEventBus instance

    Raises:
        RuntimeError: If event bus not initialized
    """
    global _event_bus
    if _event_bus is None:
        _event_bus = KafkaEventBus()
    return _event_bus


def init_event_bus(
    bootstrap_servers: str = "localhost:9092",
    group_id: str = "transport-app",
) -> KafkaEventBus:
    """Initialize the global event bus.

    Args:
        bootstrap_servers: Kafka bootstrap servers
        group_id: Consumer group ID

    Returns:
        Initialized KafkaEventBus instance
    """
    global _event_bus
    _event_bus = KafkaEventBus(
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
    )
    return _event_bus
