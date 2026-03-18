"""Pytest configuration and shared fixtures."""

import pytest
from hypothesis import settings

# Configure Hypothesis for property-based testing
settings.register_profile("ci", max_examples=1000, deadline=None)
settings.register_profile("dev", max_examples=100, deadline=None)
settings.register_profile("debug", max_examples=10, verbosity=2, deadline=None)

# Load the appropriate profile
settings.load_profile("dev")


@pytest.fixture
def sample_user_data():
    """Sample user data for testing."""
    return {
        "email": "test@example.com",
        "phone": "+1234567890",
        "name": "Test User",
    }


@pytest.fixture
def sample_booking_data():
    """Sample booking data for testing."""
    return {
        "customer_id": "customer-123",
        "vehicle_model": "economy",
        "pickup_location": {"lat": 40.7128, "lng": -74.0060},
        "dropoff_location": {"lat": 40.7589, "lng": -73.9851},
    }
