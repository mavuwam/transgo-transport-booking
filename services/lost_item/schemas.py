"""Pydantic schemas for Lost Item Service."""

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field

from shared.models.enums import LostItemStatus


class LostItemReportRequest(BaseModel):
    """Request to report a lost item."""
    trip_id: str = Field(..., min_length=1)
    reporter_id: str = Field(..., min_length=1)
    driver_id: str = Field(..., min_length=1)
    item_description: str = Field(..., min_length=5, max_length=2000)
    item_category: str = Field(..., description="e.g. phone, wallet, bag, clothing, electronics, other")
    contact_preference: str = Field(default="in_app", description="in_app, email, phone")


class LostItemReportResponse(BaseModel):
    """Lost item report response."""
    id: str
    trip_id: str
    reporter_id: str
    driver_id: str
    item_description: str
    item_category: str
    contact_preference: str
    status: str
    driver_notified_at: Optional[datetime] = None
    found_at: Optional[datetime] = None
    returned_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    closure_reason: Optional[str] = None
    return_notes: Optional[str] = None
    has_dashcam_footage: bool = False
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ItemFoundRequest(BaseModel):
    """Request to mark an item as found."""
    found_by_driver: bool = True
    notes: Optional[str] = Field(None, max_length=1000)


class ReturnCoordinationRequest(BaseModel):
    """Request to coordinate item return."""
    return_method: str = Field(..., description="pickup, delivery, drop_off")
    return_location: Optional[str] = None
    scheduled_time: Optional[datetime] = None
    notes: Optional[str] = None


class LostItemSearchRequest(BaseModel):
    """Search parameters for lost items."""
    query: Optional[str] = None
    status: Optional[str] = None
    category: Optional[str] = None
    reporter_id: Optional[str] = None
    driver_id: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None


class LostItemSearchResponse(BaseModel):
    """Paginated search results."""
    items: List[LostItemReportResponse]
    total: int
    page: int
    page_size: int


class AutoCloseResponse(BaseModel):
    """Response from auto-close job."""
    closed_count: int
    report_ids: List[str]
