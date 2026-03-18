"""Recording session management endpoints for Dashcam Service."""

from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.events.base import Event
from shared.events.kafka_bus import get_event_bus
from shared.utils.logging import get_logger

from ..models import RecordingSessionDB, RecordingFailureLogDB
from ..schemas import (
    ActivateRecordingRequest,
    ActivateRecordingResponse,
    CameraType,
    HealthCheckRequest,
    HealthCheckResponse,
    HealthStatus,
    RecordingFailureNotification,
    RecordingStatus,
    SessionStatusResponse,
    StopRecordingResponse,
)

logger = get_logger(__name__)
router = APIRouter()

# Minimum supported resolutions (width)
VALID_RESOLUTIONS = {"720p", "1080p", "1440p", "4k"}


@router.post(
    "/activate",
    response_model=ActivateRecordingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def activate_recording(
    request: ActivateRecordingRequest,
    db: AsyncSession = Depends(get_db),
) -> ActivateRecordingResponse:
    """Activate dashcam recording for a trip.

    Creates a recording session and returns WebSocket URL for video stream ingestion.
    Validates minimum 720p resolution and supports forward-facing and cabin cameras.
    """
    logger.info("Recording activation requested", trip_id=request.trip_id, driver_id=request.driver_id)

    # Validate resolution
    if request.resolution not in VALID_RESOLUTIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid resolution. Minimum 720p required. Supported: {', '.join(VALID_RESOLUTIONS)}",
        )

    # Check for existing active session for this trip
    stmt = select(RecordingSessionDB).where(
        RecordingSessionDB.trip_id == request.trip_id,
        RecordingSessionDB.status.in_(["pending", "active"]),
    )
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Active recording session already exists for trip {request.trip_id}",
        )

    session_id = str(uuid4())
    now = datetime.utcnow()

    forward_active = CameraType.FORWARD in request.cameras
    cabin_active = CameraType.CABIN in request.cameras

    session_db = RecordingSessionDB(
        session_id=session_id,
        trip_id=request.trip_id,
        driver_id=request.driver_id,
        status=RecordingStatus.ACTIVE.value,
        forward_camera_active=forward_active,
        cabin_camera_active=cabin_active,
        resolution=request.resolution,
        health_status=HealthStatus.HEALTHY.value,
        last_health_check=now,
        started_at=now,
    )
    db.add(session_db)
    await db.flush()

    # Emit event
    try:
        event_bus = get_event_bus()
        event = Event(
            event_type="dashcam.recording_started",
            source_service="dashcam",
            data={
                "session_id": session_id,
                "trip_id": request.trip_id,
                "driver_id": request.driver_id,
                "cameras": [c.value for c in request.cameras],
            },
        )
        await event_bus.publish("dashcam.events", event)
    except Exception as e:
        logger.warning("Failed to publish recording started event", error=str(e))

    await db.commit()

    websocket_url = f"/dashcam/ws/stream/{session_id}"

    logger.info("Recording session activated", session_id=session_id, trip_id=request.trip_id)

    return ActivateRecordingResponse(
        session_id=session_id,
        trip_id=request.trip_id,
        driver_id=request.driver_id,
        status=RecordingStatus.ACTIVE,
        forward_camera_active=forward_active,
        cabin_camera_active=cabin_active,
        resolution=request.resolution,
        websocket_url=websocket_url,
        started_at=now,
    )


@router.post("/stop/{session_id}", response_model=StopRecordingResponse)
async def stop_recording(
    session_id: str,
    db: AsyncSession = Depends(get_db),
) -> StopRecordingResponse:
    """Stop a recording session."""
    stmt = select(RecordingSessionDB).where(RecordingSessionDB.session_id == session_id)
    result = await db.execute(stmt)
    session = result.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recording session not found")

    if session.status not in ("active", "pending"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Session is already {session.status}",
        )

    now = datetime.utcnow()
    session.status = RecordingStatus.STOPPED.value
    session.ended_at = now
    session.updated_at = now

    await db.commit()

    logger.info("Recording session stopped", session_id=session_id)

    return StopRecordingResponse(
        session_id=session_id,
        status=RecordingStatus.STOPPED,
        ended_at=now,
    )


@router.get("/status/{session_id}", response_model=SessionStatusResponse)
async def get_session_status(
    session_id: str,
    db: AsyncSession = Depends(get_db),
) -> SessionStatusResponse:
    """Get recording session status."""
    stmt = select(RecordingSessionDB).where(RecordingSessionDB.session_id == session_id)
    result = await db.execute(stmt)
    session = result.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recording session not found")

    return SessionStatusResponse(
        session_id=session.session_id,
        trip_id=session.trip_id,
        driver_id=session.driver_id,
        status=RecordingStatus(session.status),
        forward_camera_active=session.forward_camera_active,
        cabin_camera_active=session.cabin_camera_active,
        resolution=session.resolution,
        health_status=session.health_status,
        started_at=session.started_at,
        ended_at=session.ended_at,
    )


@router.post("/health-check", response_model=HealthCheckResponse)
async def report_health_check(
    request: HealthCheckRequest,
    db: AsyncSession = Depends(get_db),
) -> HealthCheckResponse:
    """Report health check from dashcam device.

    If health status is FAILED, logs the failure and notifies the driver.
    """
    stmt = select(RecordingSessionDB).where(RecordingSessionDB.session_id == request.session_id)
    result = await db.execute(stmt)
    session = result.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recording session not found")

    now = datetime.utcnow()
    session.last_health_check = now
    session.health_status = request.status.value

    if request.status == HealthStatus.FAILED:
        session.failure_count += 1
        session.status = RecordingStatus.FAILED.value

        # Log the failure
        failure_log = RecordingFailureLogDB(
            session_id=session.session_id,
            driver_id=session.driver_id,
            trip_id=session.trip_id,
            failure_type=f"{request.camera_type.value}_camera_failure",
            error_message=str(request.details) if request.details else "Camera health check failed",
            driver_notified=True,
            notified_at=now,
        )
        db.add(failure_log)

        logger.error(
            "Recording failure detected",
            session_id=request.session_id,
            camera_type=request.camera_type.value,
            details=request.details,
        )

        # Emit failure event for driver notification
        try:
            event_bus = get_event_bus()
            event = Event(
                event_type="dashcam.recording_failed",
                source_service="dashcam",
                data={
                    "session_id": session.session_id,
                    "driver_id": session.driver_id,
                    "trip_id": session.trip_id,
                    "failure_type": f"{request.camera_type.value}_camera_failure",
                },
            )
            await event_bus.publish("dashcam.events", event)
        except Exception as e:
            logger.warning("Failed to publish failure event", error=str(e))

    await db.commit()

    message = "Health check recorded"
    if request.status == HealthStatus.FAILED:
        message = "Recording failure detected. Driver has been notified."

    return HealthCheckResponse(
        session_id=request.session_id,
        health_status=request.status.value,
        last_check=now,
        message=message,
    )


@router.websocket("/ws/stream/{session_id}")
async def video_stream_websocket(
    websocket: WebSocket,
    session_id: str,
):
    """WebSocket endpoint for video stream ingestion.

    Accepts binary video data chunks from dashcam devices.
    In production, this would forward to a media processing pipeline.
    """
    await websocket.accept()
    logger.info("WebSocket connection established for video stream", session_id=session_id)

    try:
        while True:
            # Receive binary video data chunks
            data = await websocket.receive_bytes()
            # In production: forward to media processing pipeline,
            # validate resolution, and store footage segments
            logger.debug("Received video chunk", session_id=session_id, size=len(data))
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected", session_id=session_id)
    except Exception as e:
        logger.error("WebSocket error", session_id=session_id, error=str(e))
