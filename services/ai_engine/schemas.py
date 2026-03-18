"""Pydantic schemas for AI Engine Service."""

from datetime import datetime
from typing import Optional, List, Dict

from pydantic import BaseModel, Field


# --- Demand Prediction ---

class DemandPredictionRequest(BaseModel):
    """Request for demand prediction."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    time_window_hours: int = Field(default=1, ge=1, le=24)


class DemandPredictionResponse(BaseModel):
    """Demand prediction result."""
    id: str
    location: Dict[str, float]
    predicted_demand: float
    confidence: float
    surge_active: bool
    time_window_start: datetime
    time_window_end: datetime
    driver_positioning_suggestion: Optional[str] = None


# --- User Preferences ---

class UserRecommendationResponse(BaseModel):
    """Personalized recommendations for a user."""
    user_id: str
    preferred_vehicle: Optional[str] = None
    preferred_payment: Optional[str] = None
    frequent_destinations: List[str] = []
    suggested_vehicle: str
    total_trips_analyzed: int


# --- Route Optimization ---

class RouteOptimizationRequest(BaseModel):
    """Request for optimized route."""
    origin_lat: float = Field(..., ge=-90, le=90)
    origin_lng: float = Field(..., ge=-180, le=180)
    dest_lat: float = Field(..., ge=-90, le=90)
    dest_lng: float = Field(..., ge=-180, le=180)
    departure_time: Optional[datetime] = None


class RouteOptimizationResponse(BaseModel):
    """Optimized route result."""
    standard_duration_minutes: float
    optimized_duration_minutes: float
    improvement_percentage: float
    route_waypoints: List[Dict[str, float]]
    traffic_prediction: str


# --- Dynamic Pricing ---

class PricingRequest(BaseModel):
    """Request for dynamic pricing."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    vehicle_type: str
    distance_km: float = Field(..., gt=0)


class PricingResponse(BaseModel):
    """Dynamic pricing result."""
    base_price: float
    surge_multiplier: float
    demand_factor: float
    final_price: float
    currency: str = "USD"
    price_valid_until: datetime


# --- Fraud Detection ---

class FraudCheckRequest(BaseModel):
    """Request for fraud/anomaly check."""
    user_id: str
    trip_id: Optional[str] = None
    action_type: str = Field(..., description="booking, payment, login, location")
    metadata: Dict = Field(default_factory=dict)


class FraudCheckResponse(BaseModel):
    """Fraud check result."""
    is_suspicious: bool
    risk_score: float
    alert_id: Optional[str] = None
    reasons: List[str] = []


# --- Driver Earnings ---

class EarningsSuggestionResponse(BaseModel):
    """Earnings optimization suggestions for a driver."""
    driver_id: str
    optimal_hours: List[str]
    high_demand_locations: List[Dict[str, float]]
    estimated_daily_earnings: float
    current_weekly_earnings: float
    improvement_potential_pct: float


# --- Safety Scoring ---

class SafetyScoreResponse(BaseModel):
    """Driver safety score from dashcam analysis."""
    driver_id: str
    overall_score: float
    harsh_braking_count: int
    rapid_acceleration_count: int
    speeding_count: int
    distraction_count: int
    trips_analyzed: int
    coaching_recommendations: List[str]


# --- Trip Duration Prediction ---

class TripDurationRequest(BaseModel):
    """Request for trip duration prediction."""
    origin_lat: float = Field(..., ge=-90, le=90)
    origin_lng: float = Field(..., ge=-180, le=180)
    dest_lat: float = Field(..., ge=-90, le=90)
    dest_lng: float = Field(..., ge=-180, le=180)
    vehicle_type: str = "standard"
    departure_time: Optional[datetime] = None


class TripDurationResponse(BaseModel):
    """Trip duration prediction result."""
    predicted_minutes: float
    confidence_interval_min: float
    confidence_interval_max: float
    accuracy_pct: float
    factors: List[str]
