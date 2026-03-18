"""Event schemas for all service events and dead letter queue support."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import Field

from shared.models.base import BaseModel


# --- Event Topics ---

class EventTopics:
    """Centralized event topic names."""

    BOOKING_CREATED = "booking.created"
    BOOKING_CONFIRMED = "booking.confirmed"
    BOOKING_CANCELLED = "booking.cancelled"
    BOOKING_COMPLETED = "booking.completed"

    PAYMENT_INITIATED = "payment.initiated"
    PAYMENT_COMPLETED = "payment.completed"
    PAYMENT_FAILED = "payment.failed"

    TRIP_STARTED = "trip.started"
    TRIP_COMPLETED = "trip.completed"
    TRIP_CANCELLED = "trip.cancelled"

    RATING_SUBMITTED = "rating.submitted"
    RATING_FLAGGED = "rating.flagged"

    EMERGENCY_ACTIVATED = "emergency.activated"
    EMERGENCY_RESOLVED = "emergency.resolved"

    DASHCAM_STARTED = "dashcam.started"
    DASHCAM_STOPPED = "dashcam.stopped"
    DASHCAM_INCIDENT = "dashcam.incident"

    AI_PREDICTION = "ai.prediction"
    AI_FRAUD_ALERT = "ai.fraud_alert"


# --- Event Payloads ---

class BookingEvent(BaseModel):
    """Event payload for booking-related events."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    booking_id: str
    customer_id: str
    driver_id: Optional[str] = None
    vehicle_model: Optional[str] = None
    pickup_location: Optional[Dict[str, float]] = None
    dropoff_location: Optional[Dict[str, float]] = None
    amount: Optional[float] = None
    currency: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class PaymentEvent(BaseModel):
    """Event payload for payment-related events."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    payment_id: str
    booking_id: str
    customer_id: str
    amount: float
    currency: str
    base_amount: Optional[float] = None
    base_currency: str = "USD"
    status: str = "pending"
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class TripEvent(BaseModel):
    """Event payload for trip-related events."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    trip_id: str
    booking_id: str
    driver_id: str
    customer_id: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    distance_km: Optional[float] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class RatingEvent(BaseModel):
    """Event payload for rating-related events."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    rating_id: str
    trip_id: str
    rater_id: str
    ratee_id: str
    stars: int
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class EmergencyEvent(BaseModel):
    """Event payload for emergency-related events."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    emergency_id: str
    trip_id: str
    user_id: str
    location: Optional[Dict[str, float]] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class DashcamEvent(BaseModel):
    """Event payload for dashcam-related events."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    session_id: str
    trip_id: str
    driver_id: str
    incident_id: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AIEvent(BaseModel):
    """Event payload for AI engine events."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    prediction_type: str
    data: Dict[str, Any] = Field(default_factory=dict)
    confidence: Optional[float] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# --- Dead Letter Queue ---

class DeadLetterEntry(BaseModel):
    """Entry in the dead letter queue for failed events."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    original_topic: str
    event_data: Dict[str, Any]
    error_message: str
    retry_count: int = 0
    max_retries: int = 3
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_retry_at: Optional[datetime] = None


class DeadLetterQueue:
    """In-memory dead letter queue for failed event processing."""

    def __init__(self) -> None:
        self._entries: List[DeadLetterEntry] = []

    def add(
        self, topic: str, event_data: Dict[str, Any], error_message: str
    ) -> DeadLetterEntry:
        """Add a failed event to the dead letter queue."""
        entry = DeadLetterEntry(
            original_topic=topic,
            event_data=event_data,
            error_message=error_message,
        )
        self._entries.append(entry)
        return entry

    def get_all(self) -> List[DeadLetterEntry]:
        """Get all entries in the dead letter queue."""
        return list(self._entries)

    def get_retryable(self) -> List[DeadLetterEntry]:
        """Get entries that can be retried."""
        return [e for e in self._entries if e.retry_count < e.max_retries]

    def mark_retried(self, entry_id: str) -> Optional[DeadLetterEntry]:
        """Mark an entry as retried."""
        for entry in self._entries:
            if entry.id == entry_id:
                entry.retry_count += 1
                entry.last_retry_at = datetime.utcnow()
                return entry
        return None

    def remove(self, entry_id: str) -> bool:
        """Remove an entry from the queue."""
        for i, entry in enumerate(self._entries):
            if entry.id == entry_id:
                self._entries.pop(i)
                return True
        return False

    def clear(self) -> int:
        """Clear all entries. Returns count of removed entries."""
        count = len(self._entries)
        self._entries.clear()
        return count

    @property
    def size(self) -> int:
        return len(self._entries)


# Global dead letter queue
_dlq: Optional[DeadLetterQueue] = None


def get_dead_letter_queue() -> DeadLetterQueue:
    """Get the global dead letter queue instance."""
    global _dlq
    if _dlq is None:
        _dlq = DeadLetterQueue()
    return _dlq
