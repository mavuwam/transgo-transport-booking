"""Base event and event bus interface."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Callable, Dict, Optional
from uuid import uuid4

from pydantic import Field

from shared.models.base import BaseModel


class Event(BaseModel):
    """Base event model."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    source_service: str
    data: Dict[str, Any]
    correlation_id: Optional[str] = None


class EventBus(ABC):
    """Abstract event bus interface for publish/subscribe."""

    @abstractmethod
    async def publish(self, topic: str, event: Event) -> None:
        """Publish an event to a topic."""
        pass

    @abstractmethod
    async def subscribe(
        self, topic: str, handler: Callable[[Event], None]
    ) -> None:
        """Subscribe to events on a topic."""
        pass

    @abstractmethod
    async def start(self) -> None:
        """Start the event bus."""
        pass

    @abstractmethod
    async def stop(self) -> None:
        """Stop the event bus."""
        pass
