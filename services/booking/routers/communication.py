"""Anonymous communication channel endpoints.

Requirements: 11.1, 11.2, 11.3, 11.5
"""

import uuid
from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.models.enums import BookingStatus
from shared.utils.logging import get_logger

from ..models import BookingDB, CommunicationChannelDB, CommunicationMessageDB
from ..schemas import (
    CommunicationChannelResponse,
    MessageResponse,
    SendMessageRequest,
)

logger = get_logger(__name__)
router = APIRouter()

CHANNEL_AUTO_CLOSE_HOURS = 1
MESSAGE_RETENTION_DAYS = 30

# In-memory WebSocket connections for real-time messaging
_active_connections: dict[str, list[WebSocket]] = {}


async def _emit_channel_event(event_type: str, channel_id: str, data: dict) -> None:
    """Emit a communication channel event."""
    try:
        from shared.events.kafka_bus import get_event_bus
        from shared.events.base import Event

        bus = get_event_bus()
        event = Event(
            event_type=event_type,
            source_service="booking",
            data={"channel_id": channel_id, **data},
        )
        await bus.publish("communication.events", event)
    except Exception as exc:
        logger.warning("Failed to emit channel event", error=str(exc))


@router.post("/channels", response_model=CommunicationChannelResponse, status_code=status.HTTP_201_CREATED)
async def create_channel(
    booking_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Create an anonymous communication channel for a confirmed booking.

    Requirements: 11.1
    """
    # Verify booking exists and is confirmed/active
    result = await db.execute(select(BookingDB).where(BookingDB.id == booking_id))
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if BookingStatus(booking.status) not in {BookingStatus.CONFIRMED, BookingStatus.ACTIVE}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Communication channel requires a confirmed or active booking",
        )

    if not booking.driver_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No driver assigned to this booking",
        )

    # Check if channel already exists
    existing = await db.execute(
        select(CommunicationChannelDB).where(
            CommunicationChannelDB.booking_id == booking_id
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Communication channel already exists for this booking",
        )

    channel_id = str(uuid.uuid4())
    now = datetime.utcnow()

    channel = CommunicationChannelDB(
        id=channel_id,
        booking_id=booking_id,
        customer_id=booking.customer_id,
        driver_id=booking.driver_id,
        is_active=True,
        created_at=now,
    )
    db.add(channel)
    await db.flush()
    await db.commit()

    await _emit_channel_event(
        "channel.created",
        channel_id,
        {"booking_id": booking_id},
    )

    logger.info("Communication channel created", channel_id=channel_id, booking_id=booking_id)
    return CommunicationChannelResponse(
        id=channel.id,
        booking_id=channel.booking_id,
        customer_id=channel.customer_id,
        driver_id=channel.driver_id,
        is_active=channel.is_active,
        created_at=channel.created_at,
        auto_close_at=channel.auto_close_at,
    )


@router.get("/channels/{channel_id}", response_model=CommunicationChannelResponse)
async def get_channel(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get communication channel details."""
    result = await db.execute(
        select(CommunicationChannelDB).where(CommunicationChannelDB.id == channel_id)
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")

    return CommunicationChannelResponse(
        id=channel.id,
        booking_id=channel.booking_id,
        customer_id=channel.customer_id,
        driver_id=channel.driver_id,
        is_active=channel.is_active,
        created_at=channel.created_at,
        auto_close_at=channel.auto_close_at,
    )


@router.post("/channels/{channel_id}/messages", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def send_message(
    channel_id: str,
    request: SendMessageRequest,
    db: AsyncSession = Depends(get_db),
):
    """Send a message in a communication channel.

    Requirements: 11.2, 11.3
    """
    result = await db.execute(
        select(CommunicationChannelDB).where(CommunicationChannelDB.id == channel_id)
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")

    if not channel.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Communication channel is closed",
        )

    # Verify sender is part of the channel
    if request.sender_id not in {channel.customer_id, channel.driver_id}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sender is not a participant in this channel",
        )

    sender_role = "customer" if request.sender_id == channel.customer_id else "driver"
    now = datetime.utcnow()

    message = CommunicationMessageDB(
        channel_id=channel_id,
        sender_id=request.sender_id,
        sender_role=sender_role,
        message_type=request.message_type,
        content=request.content,
        timestamp=now,
        expires_at=now + timedelta(days=MESSAGE_RETENTION_DAYS),
    )
    db.add(message)
    await db.flush()
    await db.commit()

    # Broadcast to WebSocket connections
    if channel_id in _active_connections:
        msg_data = {
            "id": message.id,
            "sender_id": message.sender_id,
            "sender_role": sender_role,
            "message_type": request.message_type,
            "content": request.content,
            "timestamp": now.isoformat(),
        }
        for ws in _active_connections[channel_id]:
            try:
                await ws.send_json(msg_data)
            except Exception:
                pass

    logger.info("Message sent", channel_id=channel_id, sender_role=sender_role)
    return MessageResponse(
        id=message.id,
        channel_id=channel_id,
        sender_id=message.sender_id,
        sender_role=sender_role,
        message_type=message.message_type,
        content=message.content,
        timestamp=message.timestamp,
    )


@router.get("/channels/{channel_id}/messages", response_model=List[MessageResponse])
async def get_messages(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get all messages in a communication channel.

    Requirements: 11.3
    """
    result = await db.execute(
        select(CommunicationChannelDB).where(CommunicationChannelDB.id == channel_id)
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")

    result = await db.execute(
        select(CommunicationMessageDB)
        .where(CommunicationMessageDB.channel_id == channel_id)
        .order_by(CommunicationMessageDB.timestamp.asc())
    )
    messages = result.scalars().all()

    return [
        MessageResponse(
            id=m.id,
            channel_id=m.channel_id,
            sender_id=m.sender_id,
            sender_role=m.sender_role,
            message_type=m.message_type,
            content=m.content,
            timestamp=m.timestamp,
        )
        for m in messages
    ]


@router.post("/channels/{channel_id}/close", response_model=CommunicationChannelResponse)
async def close_channel(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Close a communication channel.

    Requirements: 11.5
    """
    result = await db.execute(
        select(CommunicationChannelDB).where(CommunicationChannelDB.id == channel_id)
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")

    if not channel.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Channel is already closed",
        )

    now = datetime.utcnow()
    channel.is_active = False
    channel.closed_at = now
    await db.commit()

    # Disconnect WebSocket connections
    if channel_id in _active_connections:
        for ws in _active_connections[channel_id]:
            try:
                await ws.close()
            except Exception:
                pass
        del _active_connections[channel_id]

    await _emit_channel_event("channel.closed", channel_id, {"booking_id": channel.booking_id})

    logger.info("Communication channel closed", channel_id=channel_id)
    return CommunicationChannelResponse(
        id=channel.id,
        booking_id=channel.booking_id,
        customer_id=channel.customer_id,
        driver_id=channel.driver_id,
        is_active=channel.is_active,
        created_at=channel.created_at,
        auto_close_at=channel.auto_close_at,
    )


@router.post("/channels/auto-close")
async def auto_close_expired_channels(
    db: AsyncSession = Depends(get_db),
):
    """Auto-close channels 1 hour after trip completion.

    Requirements: 11.5
    """
    now = datetime.utcnow()
    result = await db.execute(
        select(CommunicationChannelDB).where(
            and_(
                CommunicationChannelDB.is_active == True,
                CommunicationChannelDB.auto_close_at != None,
                CommunicationChannelDB.auto_close_at <= now,
            )
        )
    )
    channels = result.scalars().all()

    closed_count = 0
    for channel in channels:
        channel.is_active = False
        channel.closed_at = now
        closed_count += 1

        if channel.id in _active_connections:
            for ws in _active_connections[channel.id]:
                try:
                    await ws.close()
                except Exception:
                    pass
            del _active_connections[channel.id]

    await db.commit()
    logger.info("Auto-closed expired channels", count=closed_count)
    return {"closed_count": closed_count}


@router.websocket("/ws/{channel_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    channel_id: str,
):
    """WebSocket endpoint for real-time messaging.

    Requirements: 11.1, 11.2
    """
    await websocket.accept()

    if channel_id not in _active_connections:
        _active_connections[channel_id] = []
    _active_connections[channel_id].append(websocket)

    logger.info("WebSocket connected", channel_id=channel_id)

    try:
        while True:
            data = await websocket.receive_json()
            # Broadcast to all connections on this channel
            for ws in _active_connections.get(channel_id, []):
                if ws != websocket:
                    try:
                        await ws.send_json(data)
                    except Exception:
                        pass
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected", channel_id=channel_id)
        if channel_id in _active_connections:
            _active_connections[channel_id] = [
                ws for ws in _active_connections[channel_id] if ws != websocket
            ]
            if not _active_connections[channel_id]:
                del _active_connections[channel_id]
