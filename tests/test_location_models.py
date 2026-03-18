"""Unit tests for location and map models."""

import pytest
from datetime import datetime, timedelta
from shared.models.location import (
    Coordinates,
    Location,
    RoutePoint,
    Route,
    ETA,
    LiveLocation,
)


class TestCoordinates:
    """Test Coordinates model."""

    def test_valid_coordinates(self):
        """Test creating valid coordinates."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        assert coords.latitude == 37.7749
        assert coords.longitude == -122.4194

    def test_latitude_bounds(self):
        """Test latitude validation bounds."""
        # Valid boundaries
        Coordinates(latitude=90.0, longitude=0.0)
        Coordinates(latitude=-90.0, longitude=0.0)
        
        # Invalid boundaries
        with pytest.raises(ValueError):
            Coordinates(latitude=91.0, longitude=0.0)
        
        with pytest.raises(ValueError):
            Coordinates(latitude=-91.0, longitude=0.0)

    def test_longitude_bounds(self):
        """Test longitude validation bounds."""
        # Valid boundaries
        Coordinates(latitude=0.0, longitude=180.0)
        Coordinates(latitude=0.0, longitude=-180.0)
        
        # Invalid boundaries
        with pytest.raises(ValueError):
            Coordinates(latitude=0.0, longitude=181.0)
        
        with pytest.raises(ValueError):
            Coordinates(latitude=0.0, longitude=-181.0)

    def test_distance_calculation(self):
        """Test Haversine distance calculation."""
        # San Francisco to Los Angeles (approx 559 km)
        sf = Coordinates(latitude=37.7749, longitude=-122.4194)
        la = Coordinates(latitude=34.0522, longitude=-118.2437)
        
        distance = sf.distance_to(la)
        
        # Allow 10% margin for approximation
        assert 500 < distance < 620
        
    def test_distance_same_point(self):
        """Test distance to same point is zero."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        distance = coords.distance_to(coords)
        
        assert distance < 0.001  # Essentially zero

    def test_is_within_radius(self):
        """Test radius checking."""
        center = Coordinates(latitude=37.7749, longitude=-122.4194)
        nearby = Coordinates(latitude=37.7750, longitude=-122.4195)
        far = Coordinates(latitude=40.7128, longitude=-74.0060)  # New York
        
        assert center.is_within_radius(nearby, 1.0)  # Within 1 km
        assert not center.is_within_radius(far, 100.0)  # Not within 100 km


class TestLocation:
    """Test Location model."""

    def test_create_location(self):
        """Test creating a location with all fields."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        location = Location(
            coordinates=coords,
            address="123 Main St",
            landmark="Near City Hall",
            street_name="Main Street",
            city="San Francisco",
            postal_code="94102",
            country="USA",
        )
        
        assert location.latitude == 37.7749
        assert location.longitude == -122.4194
        assert location.address == "123 Main St"
        assert location.city == "San Francisco"

    def test_location_minimal(self):
        """Test creating location with only coordinates."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        location = Location(coordinates=coords)
        
        assert location.latitude == 37.7749
        assert location.address is None

    def test_location_distance(self):
        """Test distance calculation between locations."""
        loc1 = Location(
            coordinates=Coordinates(latitude=37.7749, longitude=-122.4194),
            city="San Francisco",
        )
        loc2 = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437),
            city="Los Angeles",
        )
        
        distance = loc1.distance_to(loc2)
        assert 500 < distance < 620


class TestRoutePoint:
    """Test RoutePoint model."""

    def test_create_route_point(self):
        """Test creating a route point."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        point = RoutePoint(
            coordinates=coords,
            timestamp=datetime.utcnow(),
            speed_kmh=50.0,
            heading=90.0,
        )
        
        assert point.speed_kmh == 50.0
        assert point.heading == 90.0

    def test_heading_validation(self):
        """Test heading must be 0-360."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        
        # Valid headings
        RoutePoint(coordinates=coords, timestamp=datetime.utcnow(), heading=0.0)
        RoutePoint(coordinates=coords, timestamp=datetime.utcnow(), heading=359.9)
        
        # Invalid heading
        with pytest.raises(ValueError):
            RoutePoint(coordinates=coords, timestamp=datetime.utcnow(), heading=360.0)
        
        with pytest.raises(ValueError):
            RoutePoint(coordinates=coords, timestamp=datetime.utcnow(), heading=-1.0)


class TestRoute:
    """Test Route model."""

    def test_create_route(self):
        """Test creating a route."""
        origin = Location(
            coordinates=Coordinates(latitude=37.7749, longitude=-122.4194),
            city="San Francisco",
        )
        destination = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437),
            city="Los Angeles",
        )
        
        route = Route(
            origin=origin,
            destination=destination,
            distance_km=559.0,
            estimated_duration_minutes=360,
        )
        
        assert route.distance_km == 559.0
        assert route.estimated_duration_minutes == 360

    def test_straight_line_distance(self):
        """Test straight-line distance calculation."""
        origin = Location(
            coordinates=Coordinates(latitude=37.7749, longitude=-122.4194)
        )
        destination = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)
        )
        
        route = Route(
            origin=origin,
            destination=destination,
            distance_km=559.0,
            estimated_duration_minutes=360,
        )
        
        straight_distance = route.calculate_straight_line_distance()
        assert 500 < straight_distance < 620

    def test_add_waypoint(self):
        """Test adding waypoints to route."""
        origin = Location(coordinates=Coordinates(latitude=37.7749, longitude=-122.4194))
        destination = Location(coordinates=Coordinates(latitude=34.0522, longitude=-118.2437))
        
        route = Route(
            origin=origin,
            destination=destination,
            distance_km=559.0,
            estimated_duration_minutes=360,
        )
        
        waypoint = RoutePoint(
            coordinates=Coordinates(latitude=36.0, longitude=-120.0),
            timestamp=datetime.utcnow(),
        )
        
        route.add_waypoint(waypoint)
        assert len(route.waypoints) == 1

    def test_calculate_actual_distance(self):
        """Test calculating distance from waypoints."""
        origin = Location(coordinates=Coordinates(latitude=37.7749, longitude=-122.4194))
        destination = Location(coordinates=Coordinates(latitude=34.0522, longitude=-118.2437))
        
        route = Route(
            origin=origin,
            destination=destination,
            distance_km=559.0,
            estimated_duration_minutes=360,
        )
        
        # Add waypoints
        route.add_waypoint(
            RoutePoint(
                coordinates=Coordinates(latitude=37.0, longitude=-121.0),
                timestamp=datetime.utcnow(),
            )
        )
        route.add_waypoint(
            RoutePoint(
                coordinates=Coordinates(latitude=36.0, longitude=-120.0),
                timestamp=datetime.utcnow(),
            )
        )
        
        distance = route.calculate_actual_distance()
        assert distance > 0

    def test_traffic_condition_validation(self):
        """Test traffic condition validation."""
        origin = Location(coordinates=Coordinates(latitude=37.7749, longitude=-122.4194))
        destination = Location(coordinates=Coordinates(latitude=34.0522, longitude=-118.2437))
        
        # Valid conditions
        route = Route(
            origin=origin,
            destination=destination,
            distance_km=559.0,
            estimated_duration_minutes=360,
            traffic_condition="light",
        )
        assert route.traffic_condition == "light"
        
        # Invalid condition
        with pytest.raises(ValueError):
            Route(
                origin=origin,
                destination=destination,
                distance_km=559.0,
                estimated_duration_minutes=360,
                traffic_condition="invalid",
            )

    def test_detect_deviation(self):
        """Test route deviation detection."""
        origin = Location(coordinates=Coordinates(latitude=37.7749, longitude=-122.4194))
        destination = Location(coordinates=Coordinates(latitude=34.0522, longitude=-118.2437))
        
        route = Route(
            origin=origin,
            destination=destination,
            distance_km=559.0,
            estimated_duration_minutes=360,
        )
        
        # Add waypoint on route
        route.add_waypoint(
            RoutePoint(
                coordinates=Coordinates(latitude=36.0, longitude=-120.0),
                timestamp=datetime.utcnow(),
            )
        )
        
        # Test location close to waypoint (no deviation)
        close_location = Coordinates(latitude=36.001, longitude=-120.001)
        assert not route.detect_deviation(close_location, threshold_m=500.0)
        
        # Test location far from route (deviation)
        far_location = Coordinates(latitude=40.0, longitude=-100.0)
        assert route.detect_deviation(far_location, threshold_m=500.0)

    def test_progress_percentage(self):
        """Test route progress calculation."""
        origin = Location(coordinates=Coordinates(latitude=37.7749, longitude=-122.4194))
        destination = Location(coordinates=Coordinates(latitude=34.0522, longitude=-118.2437))
        
        route = Route(
            origin=origin,
            destination=destination,
            distance_km=100.0,
            estimated_duration_minutes=60,
        )
        
        # No waypoints = 0% progress
        assert route.get_progress_percentage() == 0.0


class TestETA:
    """Test ETA model."""

    def test_create_eta(self):
        """Test creating an ETA."""
        destination = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)
        )
        arrival_time = datetime.utcnow() + timedelta(minutes=30)
        
        eta = ETA(
            destination=destination,
            estimated_arrival_time=arrival_time,
            estimated_duration_minutes=30,
            distance_remaining_km=25.0,
        )
        
        assert eta.estimated_duration_minutes == 30
        assert eta.distance_remaining_km == 25.0

    def test_update_eta(self):
        """Test updating ETA."""
        destination = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)
        )
        arrival_time = datetime.utcnow() + timedelta(minutes=30)
        
        eta = ETA(
            destination=destination,
            estimated_arrival_time=arrival_time,
            estimated_duration_minutes=30,
            distance_remaining_km=25.0,
        )
        
        initial_count = eta.update_count
        
        new_arrival = datetime.utcnow() + timedelta(minutes=35)
        eta.update_eta(new_arrival, 35, 20.0, traffic_delay=5)
        
        assert eta.estimated_duration_minutes == 35
        assert eta.traffic_delay_minutes == 5
        assert eta.update_count == initial_count + 1

    def test_is_stale(self):
        """Test ETA staleness check."""
        destination = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)
        )
        arrival_time = datetime.utcnow() + timedelta(minutes=30)
        
        eta = ETA(
            destination=destination,
            estimated_arrival_time=arrival_time,
            estimated_duration_minutes=30,
            distance_remaining_km=25.0,
        )
        
        # Fresh ETA
        assert not eta.is_stale(max_age_seconds=10)

    def test_calculate_average_speed(self):
        """Test average speed calculation."""
        destination = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)
        )
        arrival_time = datetime.utcnow() + timedelta(minutes=60)
        
        eta = ETA(
            destination=destination,
            estimated_arrival_time=arrival_time,
            estimated_duration_minutes=60,
            distance_remaining_km=60.0,
        )
        
        speed = eta.calculate_average_speed_kmh()
        assert speed == 60.0  # 60 km in 60 minutes = 60 km/h

    def test_arrival_time_range(self):
        """Test arrival time range calculation."""
        destination = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)
        )
        arrival_time = datetime.utcnow() + timedelta(minutes=30)
        
        eta = ETA(
            destination=destination,
            estimated_arrival_time=arrival_time,
            estimated_duration_minutes=30,
            distance_remaining_km=25.0,
        )
        
        earliest, latest = eta.get_arrival_time_range(margin_minutes=5)
        
        assert earliest < arrival_time
        assert latest > arrival_time
        assert (latest - earliest).total_seconds() == 600  # 10 minutes total

    def test_confidence_level_validation(self):
        """Test confidence level must be 0-1."""
        destination = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)
        )
        arrival_time = datetime.utcnow() + timedelta(minutes=30)
        
        # Valid confidence
        ETA(
            destination=destination,
            estimated_arrival_time=arrival_time,
            estimated_duration_minutes=30,
            distance_remaining_km=25.0,
            confidence_level=0.95,
        )
        
        # Invalid confidence
        with pytest.raises(ValueError):
            ETA(
                destination=destination,
                estimated_arrival_time=arrival_time,
                estimated_duration_minutes=30,
                distance_remaining_km=25.0,
                confidence_level=1.5,
            )


class TestLiveLocation:
    """Test LiveLocation model."""

    def test_create_live_location(self):
        """Test creating a live location."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        
        live_loc = LiveLocation(
            driver_id="driver123",
            trip_id="trip456",
            coordinates=coords,
            speed_kmh=50.0,
            heading=90.0,
        )
        
        assert live_loc.driver_id == "driver123"
        assert live_loc.speed_kmh == 50.0

    def test_update_position(self):
        """Test updating position."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        
        live_loc = LiveLocation(
            driver_id="driver123",
            coordinates=coords,
        )
        
        new_coords = Coordinates(latitude=37.7750, longitude=-122.4195)
        live_loc.update_position(new_coords, speed_kmh=60.0, heading=180.0)
        
        assert live_loc.coordinates.latitude == 37.7750
        assert live_loc.speed_kmh == 60.0
        assert live_loc.heading == 180.0

    def test_is_moving_detection(self):
        """Test moving detection based on speed."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        
        live_loc = LiveLocation(
            driver_id="driver123",
            coordinates=coords,
        )
        
        # Update with high speed - should be moving
        live_loc.update_position(coords, speed_kmh=50.0)
        assert live_loc.is_moving
        
        # Update with low speed - should not be moving
        live_loc.update_position(coords, speed_kmh=0.5)
        assert not live_loc.is_moving

    def test_distance_from_location(self):
        """Test distance calculation from location."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        
        live_loc = LiveLocation(
            driver_id="driver123",
            coordinates=coords,
        )
        
        target = Location(
            coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)
        )
        
        distance = live_loc.distance_from(target)
        assert 500 < distance < 620

    def test_heading_validation(self):
        """Test heading validation."""
        coords = Coordinates(latitude=37.7749, longitude=-122.4194)
        
        # Valid heading
        LiveLocation(
            driver_id="driver123",
            coordinates=coords,
            heading=359.9,
        )
        
        # Invalid heading
        with pytest.raises(ValueError):
            LiveLocation(
                driver_id="driver123",
                coordinates=coords,
                heading=360.0,
            )
