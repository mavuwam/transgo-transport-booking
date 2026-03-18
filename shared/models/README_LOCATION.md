# Location and Map Models

This module provides comprehensive location tracking, route management, and ETA calculation models for the transport booking system.

## Models

### Coordinates

Basic geographic coordinates with validation and distance calculations.

**Fields:**
- `latitude`: Latitude coordinate (-90 to 90 degrees)
- `longitude`: Longitude coordinate (-180 to 180 degrees)

**Methods:**
- `distance_to(other)`: Calculate distance to another coordinate using Haversine formula (returns km)
- `is_within_radius(other, radius_km)`: Check if another coordinate is within a given radius

**Example:**
```python
from shared.models.location import Coordinates

coords = Coordinates(latitude=37.7749, longitude=-122.4194)
other = Coordinates(latitude=34.0522, longitude=-118.2437)

distance = coords.distance_to(other)  # ~559 km
is_nearby = coords.is_within_radius(other, 100.0)  # False
```

### Location

Enhanced geographic location with coordinates and metadata.

**Fields:**
- `coordinates`: Coordinates object
- `address`: Human-readable address (optional)
- `landmark`: Nearby landmark for identification (optional)
- `street_name`: Street name (optional)
- `city`: City name (optional)
- `postal_code`: Postal/ZIP code (optional)
- `country`: Country name (optional)

**Properties:**
- `latitude`: Convenience property to access coordinates.latitude
- `longitude`: Convenience property to access coordinates.longitude

**Methods:**
- `distance_to(other)`: Calculate distance to another location
- `is_within_radius(other, radius_km)`: Check if within radius

**Example:**
```python
from shared.models.location import Location, Coordinates

location = Location(
    coordinates=Coordinates(latitude=37.7749, longitude=-122.4194),
    address="123 Main St",
    city="San Francisco",
    postal_code="94102",
    country="USA"
)

print(location.latitude)  # 37.7749
```

### RoutePoint

A point along a route with timestamp and movement data.

**Fields:**
- `coordinates`: Geographic coordinates
- `timestamp`: Time when this point was recorded
- `speed_kmh`: Speed at this point in km/h (optional)
- `heading`: Heading/bearing in degrees 0-360 (optional)

**Example:**
```python
from shared.models.location import RoutePoint, Coordinates
from datetime import datetime

point = RoutePoint(
    coordinates=Coordinates(latitude=37.7749, longitude=-122.4194),
    timestamp=datetime.utcnow(),
    speed_kmh=50.0,
    heading=90.0  # East
)
```

### Route

Route information with path tracking and deviation detection.

**Fields:**
- `id`: Unique route identifier (optional)
- `origin`: Starting location
- `destination`: Ending location
- `waypoints`: List of RoutePoint objects along the route
- `distance_km`: Total route distance in kilometers
- `estimated_duration_minutes`: Estimated duration
- `actual_duration_minutes`: Actual duration (optional)
- `traffic_condition`: Current traffic (light/moderate/heavy/unknown)
- `route_geometry`: Encoded route path (polyline or GeoJSON)
- `alternative_routes_available`: Whether alternatives exist
- `deviation_detected`: Whether route deviation was detected
- `deviation_distance_m`: Distance of deviation in meters

**Methods:**
- `calculate_straight_line_distance()`: Get straight-line distance between origin and destination
- `add_waypoint(point)`: Add a waypoint to the route
- `calculate_actual_distance()`: Calculate actual distance from waypoints
- `detect_deviation(current_location, threshold_m)`: Detect if current location deviates from route
- `get_progress_percentage()`: Calculate route progress as percentage (0-100)

**Example:**
```python
from shared.models.location import Route, Location, RoutePoint, Coordinates
from datetime import datetime

route = Route(
    origin=Location(coordinates=Coordinates(latitude=37.7749, longitude=-122.4194)),
    destination=Location(coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)),
    distance_km=559.0,
    estimated_duration_minutes=360,
    traffic_condition="moderate"
)

# Add waypoint
waypoint = RoutePoint(
    coordinates=Coordinates(latitude=36.0, longitude=-120.0),
    timestamp=datetime.utcnow()
)
route.add_waypoint(waypoint)

# Check for deviation
current = Coordinates(latitude=36.5, longitude=-119.5)
is_deviated = route.detect_deviation(current, threshold_m=500.0)
```

### ETA

Estimated Time of Arrival with dynamic updates and confidence tracking.

**Fields:**
- `id`: Unique ETA identifier (optional)
- `route_id`: Associated route ID (optional)
- `destination`: Destination location
- `estimated_arrival_time`: Estimated arrival timestamp
- `estimated_duration_minutes`: Estimated duration from now
- `distance_remaining_km`: Remaining distance
- `current_location`: Current location for ETA calculation (optional)
- `traffic_delay_minutes`: Additional delay due to traffic
- `confidence_level`: Confidence level of ETA (0-1)
- `last_updated_at`: Last ETA update timestamp
- `update_count`: Number of times ETA was updated
- `historical_accuracy_minutes`: Historical accuracy margin (optional)

**Methods:**
- `update_eta(new_arrival_time, new_duration_minutes, new_distance_km, traffic_delay)`: Update ETA with new estimates
- `is_stale(max_age_seconds)`: Check if ETA needs updating (default 10 seconds)
- `calculate_average_speed_kmh()`: Calculate average speed based on remaining distance and time
- `get_arrival_time_range(margin_minutes)`: Get arrival time range with margin
- `should_notify_user(threshold_minutes)`: Determine if user should be notified of ETA change

**Example:**
```python
from shared.models.location import ETA, Location, Coordinates
from datetime import datetime, timedelta

eta = ETA(
    destination=Location(coordinates=Coordinates(latitude=34.0522, longitude=-118.2437)),
    estimated_arrival_time=datetime.utcnow() + timedelta(minutes=30),
    estimated_duration_minutes=30,
    distance_remaining_km=25.0,
    confidence_level=0.9
)

# Update ETA based on traffic
if eta.is_stale(max_age_seconds=10):
    new_arrival = datetime.utcnow() + timedelta(minutes=35)
    eta.update_eta(new_arrival, 35, 20.0, traffic_delay=5)
    
    if eta.should_notify_user(threshold_minutes=2):
        print("Notify user of ETA change")

# Get arrival time range
earliest, latest = eta.get_arrival_time_range(margin_minutes=5)
```

### LiveLocation

Real-time location tracking for active trips.

**Fields:**
- `id`: Unique tracking identifier (optional)
- `driver_id`: Driver being tracked
- `trip_id`: Associated trip ID (optional)
- `booking_id`: Associated booking ID (optional)
- `coordinates`: Current coordinates
- `speed_kmh`: Current speed in km/h (optional)
- `heading`: Current heading in degrees 0-360 (optional)
- `accuracy_meters`: Location accuracy in meters (optional)
- `is_moving`: Whether vehicle is currently moving
- `last_update_interval_seconds`: Seconds since last update (optional)

**Methods:**
- `is_update_overdue(expected_interval_seconds)`: Check if location update is overdue (default 3 seconds)
- `distance_from(location)`: Calculate distance from a location
- `update_position(coordinates, speed_kmh, heading, accuracy_meters)`: Update current position

**Example:**
```python
from shared.models.location import LiveLocation, Coordinates

live_loc = LiveLocation(
    driver_id="driver123",
    trip_id="trip456",
    coordinates=Coordinates(latitude=37.7749, longitude=-122.4194),
    speed_kmh=50.0,
    heading=90.0
)

# Update position (every 3 seconds during active trip)
new_coords = Coordinates(latitude=37.7750, longitude=-122.4195)
live_loc.update_position(new_coords, speed_kmh=55.0, heading=92.0)

# Check if update is overdue
if live_loc.is_update_overdue(expected_interval_seconds=3):
    print("Location update is overdue!")
```

## Requirements Mapping

This module implements the following requirements:

### Requirement 13.1: Real-time Location Tracking
- **LiveLocation** model provides real-time driver location tracking
- Updates every 3 seconds during active trips (enforced by `is_update_overdue()`)
- Tracks speed, heading, and accuracy

### Requirement 13.3: Route Visualization
- **Route** model stores complete route information
- Supports waypoints for detailed path tracking
- Provides route geometry storage (polyline/GeoJSON)
- Calculates actual distance traveled
- Tracks route progress percentage

### Requirement 13.4: ETA Calculation
- **ETA** model provides dynamic ETA calculations
- Updates every 10 seconds (enforced by `is_stale()`)
- Considers traffic conditions and delays
- Provides confidence levels
- Calculates arrival time ranges

### Additional Features

**Coordinate Validation:**
- Latitude: -90 to 90 degrees
- Longitude: -180 to 180 degrees
- Heading: 0 to 360 degrees

**Distance Calculations:**
- Haversine formula for accurate distance calculation
- Supports radius-based proximity checks
- Calculates straight-line and actual traveled distances

**Route Deviation Detection:**
- Configurable deviation threshold (default 500 meters)
- Automatic deviation flagging
- Tracks deviation distance

**Traffic Awareness:**
- Traffic condition tracking (light/moderate/heavy)
- Traffic delay calculation
- Dynamic ETA updates based on traffic

## Usage in Services

### Map Service (Task 9)
The Map Service will use these models for:
- Real-time location tracking with **LiveLocation**
- Route calculation and visualization with **Route**
- ETA calculation and updates with **ETA**
- Deviation detection and notifications

### Trip Manager Service (Task 10)
The Trip Manager will use these models for:
- Storing route geometry with **Route**
- Recording actual paths taken with **RoutePoint**
- Historical route data for dispute resolution

### Booking System (Task 6)
The Booking System will use these models for:
- Pickup/dropoff location management with **Location**
- Driver proximity checks with **Coordinates.is_within_radius()**
- Estimated arrival time display with **ETA**

## Testing

Comprehensive unit tests are provided in `tests/test_location_models.py`:
- Coordinate validation and distance calculations
- Location creation and distance methods
- Route waypoint management and deviation detection
- ETA updates and staleness checks
- Live location tracking and position updates

Run tests with:
```bash
pytest tests/test_location_models.py -v
```

## Integration with Existing Models

The **Location** model in this module is an enhanced version of the basic Location model in `booking.py`. The booking module can continue using its simpler Location model, or be updated to use this enhanced version for additional features like:
- More detailed address information
- Distance calculations
- Radius-based proximity checks

To migrate, update imports in `booking.py`:
```python
from .location import Location, Coordinates
```
