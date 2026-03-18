"""Cross-service workflow orchestration.

Coordinates multi-service workflows:
- Booking → Payment
- Trip completion → Rating prompt
- Emergency → Dashcam preservation
- AI → Booking recommendations
"""

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import uuid4

import httpx

from shared.utils.config import get_settings
from shared.utils.logging import get_logger
from .event_schemas import (
    BookingEvent,
    DashcamEvent,
    DeadLetterQueue,
    EmergencyEvent,
    EventTopics,
    PaymentEvent,
    RatingEvent,
    TripEvent,
    get_dead_letter_queue,
)

logger = get_logger(__name__)


class WorkflowOrchestrator:
    """Orchestrates cross-service workflows."""

    def __init__(self, http_client: Optional[httpx.AsyncClient] = None) -> None:
        self._client = http_client
        self._dlq = get_dead_letter_queue()

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=10.0)
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    # --- Booking → Payment Workflow ---

    async def booking_to_payment(
        self,
        booking_id: str,
        customer_id: str,
        amount: float,
        currency: str,
    ) -> Dict[str, Any]:
        """Initiate payment after booking confirmation.

        Args:
            booking_id: Confirmed booking ID.
            customer_id: Customer ID.
            amount: Payment amount.
            currency: Payment currency code.

        Returns:
            Workflow result with payment status.
        """
        settings = get_settings()
        event = PaymentEvent(
            event_type=EventTopics.PAYMENT_INITIATED,
            payment_id=str(uuid4()),
            booking_id=booking_id,
            customer_id=customer_id,
            amount=amount,
            currency=currency,
        )

        try:
            client = self._get_client()
            response = await client.post(
                f"{settings.payment_service_url}/payments/process",
                json={
                    "booking_id": booking_id,
                    "customer_id": customer_id,
                    "amount": amount,
                    "currency": currency,
                },
            )
            if response.status_code in (200, 201):
                logger.info(
                    "Booking→Payment workflow completed",
                    booking_id=booking_id,
                )
                return {
                    "status": "success",
                    "workflow": "booking_to_payment",
                    "booking_id": booking_id,
                    "payment_event": event.model_dump(mode="json"),
                }
            else:
                raise Exception(f"Payment service returned {response.status_code}")
        except Exception as e:
            logger.error(
                "Booking→Payment workflow failed",
                booking_id=booking_id,
                error=str(e),
            )
            self._dlq.add(
                topic=EventTopics.PAYMENT_INITIATED,
                event_data=event.model_dump(mode="json"),
                error_message=str(e),
            )
            return {
                "status": "failed",
                "workflow": "booking_to_payment",
                "booking_id": booking_id,
                "error": str(e),
            }

    # --- Trip Completion → Rating Workflow ---

    async def trip_completion_to_rating(
        self,
        trip_id: str,
        booking_id: str,
        driver_id: str,
        customer_id: str,
    ) -> Dict[str, Any]:
        """Prompt rating after trip completion.

        Args:
            trip_id: Completed trip ID.
            booking_id: Associated booking ID.
            driver_id: Driver ID.
            customer_id: Customer ID.

        Returns:
            Workflow result with rating prompt status.
        """
        settings = get_settings()
        event = TripEvent(
            event_type=EventTopics.TRIP_COMPLETED,
            trip_id=trip_id,
            booking_id=booking_id,
            driver_id=driver_id,
            customer_id=customer_id,
            end_time=datetime.utcnow(),
        )

        try:
            client = self._get_client()
            response = await client.post(
                f"{settings.rating_service_url}/ratings/prompt",
                json={
                    "trip_id": trip_id,
                    "driver_id": driver_id,
                    "customer_id": customer_id,
                },
            )
            logger.info(
                "Trip→Rating workflow completed",
                trip_id=trip_id,
            )
            return {
                "status": "success",
                "workflow": "trip_to_rating",
                "trip_id": trip_id,
                "trip_event": event.model_dump(mode="json"),
            }
        except Exception as e:
            logger.error(
                "Trip→Rating workflow failed",
                trip_id=trip_id,
                error=str(e),
            )
            self._dlq.add(
                topic=EventTopics.TRIP_COMPLETED,
                event_data=event.model_dump(mode="json"),
                error_message=str(e),
            )
            return {
                "status": "failed",
                "workflow": "trip_to_rating",
                "trip_id": trip_id,
                "error": str(e),
            }

    # --- Emergency → Dashcam Preservation Workflow ---

    async def emergency_to_dashcam(
        self,
        emergency_id: str,
        trip_id: str,
        user_id: str,
        location: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """Preserve dashcam footage on emergency activation.

        Args:
            emergency_id: Emergency incident ID.
            trip_id: Active trip ID.
            user_id: User who activated emergency.
            location: Current location coordinates.

        Returns:
            Workflow result with dashcam preservation status.
        """
        settings = get_settings()
        event = EmergencyEvent(
            event_type=EventTopics.EMERGENCY_ACTIVATED,
            emergency_id=emergency_id,
            trip_id=trip_id,
            user_id=user_id,
            location=location,
        )

        try:
            client = self._get_client()
            response = await client.post(
                f"{settings.dashcam_service_url}/dashcam/flag-incident",
                json={
                    "trip_id": trip_id,
                    "incident_type": "emergency",
                    "description": f"Emergency activated by user {user_id}",
                },
            )
            logger.info(
                "Emergency→Dashcam workflow completed",
                emergency_id=emergency_id,
                trip_id=trip_id,
            )
            return {
                "status": "success",
                "workflow": "emergency_to_dashcam",
                "emergency_id": emergency_id,
                "emergency_event": event.model_dump(mode="json"),
            }
        except Exception as e:
            logger.error(
                "Emergency→Dashcam workflow failed",
                emergency_id=emergency_id,
                error=str(e),
            )
            self._dlq.add(
                topic=EventTopics.EMERGENCY_ACTIVATED,
                event_data=event.model_dump(mode="json"),
                error_message=str(e),
            )
            return {
                "status": "failed",
                "workflow": "emergency_to_dashcam",
                "emergency_id": emergency_id,
                "error": str(e),
            }

    # --- AI → Booking Recommendations Workflow ---

    async def ai_to_booking_recommendations(
        self,
        customer_id: str,
        pickup_location: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """Get AI recommendations for booking flow.

        Args:
            customer_id: Customer requesting booking.
            pickup_location: Pickup location for context.

        Returns:
            Workflow result with AI recommendations.
        """
        settings = get_settings()

        try:
            client = self._get_client()
            response = await client.get(
                f"{settings.ai_engine_url}/ai/recommendations/{customer_id}",
            )
            if response.status_code == 200:
                recommendations = response.json()
            else:
                recommendations = {"vehicle_model": "standard", "note": "default"}

            logger.info(
                "AI→Booking workflow completed",
                customer_id=customer_id,
            )
            return {
                "status": "success",
                "workflow": "ai_to_booking",
                "customer_id": customer_id,
                "recommendations": recommendations,
            }
        except Exception as e:
            logger.error(
                "AI→Booking workflow failed",
                customer_id=customer_id,
                error=str(e),
            )
            # AI failures are non-critical; return defaults
            return {
                "status": "degraded",
                "workflow": "ai_to_booking",
                "customer_id": customer_id,
                "recommendations": {"vehicle_model": "standard", "note": "default fallback"},
            }


# Global orchestrator
_orchestrator: Optional[WorkflowOrchestrator] = None


def get_workflow_orchestrator() -> WorkflowOrchestrator:
    """Get the global workflow orchestrator instance."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = WorkflowOrchestrator()
    return _orchestrator
