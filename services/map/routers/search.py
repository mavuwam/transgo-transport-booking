"""Address search, autocomplete, and pickup/dropoff endpoints (Requirements 13.6, 13.7, 13.8, 13.9)."""

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from shared.utils.logging import get_logger

from ..map_utils import (
    customer_location_store,
    haversine_distance,
    mapping_api,
)
from ..schemas import (
    AddressSearchResponse,
    AddressSearchResult,
    AutocompleteResponse,
    CustomerLocationResponse,
    PinPlacementRequest,
    PinPlacementResponse,
)

router = APIRouter()
logger = get_logger(__name__)


@router.get("/search-address", response_model=AddressSearchResponse)
async def search_address(
    query: str = Query(..., min_length=1, max_length=500),
    latitude: float = Query(None, ge=-90.0, le=90.0),
    longitude: float = Query(None, ge=-180.0, le=180.0),
    limit: int = Query(5, ge=1, le=20),
):
    """Search for addresses and locations (Requirement 13.6, 13.9).

    Provides nearby landmarks and street name lookup.
    """
    geocode_results = await mapping_api.geocode(query)

    results = []
    for r in geocode_results[:limit]:
        distance = None
        if latitude is not None and longitude is not None:
            distance = round(haversine_distance(latitude, longitude, r.latitude, r.longitude), 2)

        results.append(AddressSearchResult(
            address=r.address or "",
            latitude=r.latitude,
            longitude=r.longitude,
            landmark=r.landmark,
            street_name=r.street_name,
            city=r.city,
            country=r.country,
            distance_km=distance,
        ))

    return AddressSearchResponse(
        query=query,
        results=results,
        total=len(results),
    )


@router.get("/autocomplete", response_model=AutocompleteResponse)
async def address_autocomplete(
    query: str = Query(..., min_length=1, max_length=500),
    latitude: float = Query(None, ge=-90.0, le=90.0),
    longitude: float = Query(None, ge=-180.0, le=180.0),
    limit: int = Query(5, ge=1, le=10),
):
    """Address autocomplete for pickup/dropoff selection (Requirement 13.6)."""
    geocode_results = await mapping_api.geocode(query)

    suggestions = []
    for r in geocode_results[:limit]:
        distance = None
        if latitude is not None and longitude is not None:
            distance = round(haversine_distance(latitude, longitude, r.latitude, r.longitude), 2)

        suggestions.append(AddressSearchResult(
            address=r.address or "",
            latitude=r.latitude,
            longitude=r.longitude,
            landmark=r.landmark,
            street_name=r.street_name,
            city=r.city,
            country=r.country,
            distance_km=distance,
        ))

    return AutocompleteResponse(
        query=query,
        suggestions=suggestions,
    )


@router.post("/pin", response_model=PinPlacementResponse)
async def place_pin(request: PinPlacementRequest):
    """Place a pickup or dropoff pin on the map (Requirement 13.6).

    Reverse geocodes the coordinates to provide address information.
    """
    geocode_result = await mapping_api.reverse_geocode(request.latitude, request.longitude)

    pin_id = str(uuid.uuid4())

    logger.info(
        "Pin placed",
        pin_id=pin_id,
        pin_type=request.pin_type,
        lat=request.latitude,
        lon=request.longitude,
    )

    return PinPlacementResponse(
        pin_id=pin_id,
        latitude=request.latitude,
        longitude=request.longitude,
        pin_type=request.pin_type,
        address=geocode_result.address,
        street_name=geocode_result.street_name,
        landmark=geocode_result.landmark,
        city=geocode_result.city,
        country=geocode_result.country,
    )


@router.post("/customer-location")
async def update_customer_location(
    customer_id: str = Query(..., min_length=1),
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
    accuracy_meters: float = Query(None, ge=0.0),
):
    """Update customer's current location (Requirement 13.7).

    Displays customer location on map during booking and active trips.
    """
    geocode_result = await mapping_api.reverse_geocode(latitude, longitude)

    customer_location_store.update(customer_id, {
        "latitude": latitude,
        "longitude": longitude,
        "address": geocode_result.address,
        "accuracy_meters": accuracy_meters,
    })

    return {
        "status": "updated",
        "customer_id": customer_id,
        "latitude": latitude,
        "longitude": longitude,
        "address": geocode_result.address,
    }


@router.get("/customer-location/{customer_id}", response_model=CustomerLocationResponse)
async def get_customer_location(customer_id: str):
    """Get customer's current location (Requirement 13.7)."""
    location = customer_location_store.get(customer_id)
    if not location:
        raise HTTPException(status_code=404, detail=f"No location for customer {customer_id}")

    return CustomerLocationResponse(
        customer_id=customer_id,
        latitude=location["latitude"],
        longitude=location["longitude"],
        address=location.get("address"),
        accuracy_meters=location.get("accuracy_meters"),
        last_updated=location.get("last_updated", datetime.utcnow()),
    )
