"""Tests for shared data models."""

import pytest
from datetime import datetime
from hypothesis import given, strategies as st

from shared.models.base import BaseModel, TimestampMixin
from shared.models.enums import (
    VerificationStatus,
    BookingStatus,
    VehicleModel,
    ParcelSize,
)


class TestEnums:
    """Test enumeration types."""

    def test_verification_status_values(self):
        """Test verification status enum has expected values."""
        assert VerificationStatus.PENDING == "pending"
        assert VerificationStatus.VERIFIED == "verified"
        assert VerificationStatus.REJECTED == "rejected"

    def test_booking_status_values(self):
        """Test booking status enum has expected values."""
        assert BookingStatus.PENDING == "pending"
        assert BookingStatus.CONFIRMED == "confirmed"
        assert BookingStatus.ACTIVE == "active"
        assert BookingStatus.COMPLETED == "completed"
        assert BookingStatus.CANCELLED == "cancelled"

    def test_vehicle_model_values(self):
        """Test vehicle model enum has at least three categories."""
        models = list(VehicleModel)
        assert len(models) >= 3
        assert VehicleModel.ECONOMY in models
        assert VehicleModel.STANDARD in models
        assert VehicleModel.PREMIUM in models

    def test_parcel_size_values(self):
        """Test parcel size enum has three categories."""
        sizes = list(ParcelSize)
        assert len(sizes) == 3
        assert ParcelSize.SMALL in sizes
        assert ParcelSize.MEDIUM in sizes
        assert ParcelSize.LARGE in sizes


class TestBaseModel:
    """Test base model functionality."""

    def test_base_model_creation(self):
        """Test base model can be instantiated."""

        class TestModel(BaseModel):
            name: str
            value: int

        model = TestModel(name="test", value=42)
        assert model.name == "test"
        assert model.value == 42

    def test_base_model_validation(self):
        """Test base model validates types."""

        class TestModel(BaseModel):
            name: str
            value: int

        with pytest.raises(Exception):  # Pydantic validation error
            TestModel(name="test", value="not an int")


class TestTimestampMixin:
    """Test timestamp mixin functionality."""

    def test_timestamp_mixin_auto_creates_timestamps(self):
        """Test timestamp mixin automatically creates timestamps."""

        class TestModel(TimestampMixin):
            name: str

        model = TestModel(name="test")
        assert isinstance(model.created_at, datetime)
        assert isinstance(model.updated_at, datetime)

    def test_timestamp_mixin_update_timestamp(self):
        """Test timestamp mixin can update timestamp."""

        class TestModel(TimestampMixin):
            name: str

        model = TestModel(name="test")
        original_updated_at = model.updated_at

        # Small delay to ensure timestamp changes
        import time

        time.sleep(0.01)

        model.update_timestamp()
        assert model.updated_at > original_updated_at


@pytest.mark.property
class TestBaseModelProperties:
    """Property-based tests for base models."""

    @given(
        st.text(min_size=1).filter(lambda s: s.strip() != ""),  # Ensure non-empty after stripping
        st.integers()
    )
    def test_base_model_accepts_any_valid_data(self, name: str, value: int):
        """Property: Base model accepts any valid typed data."""

        class TestModel(BaseModel):
            name: str
            value: int

        model = TestModel(name=name, value=value)
        # BaseModel strips whitespace from strings, so compare stripped values
        assert model.name == name.strip()
        assert model.value == value



class TestUserModels:
    """Test user and authentication models."""

    def test_contact_information_creation(self):
        """Test contact information model creation."""
        from shared.models.user import ContactInformation

        contact = ContactInformation(
            email="test@example.com",
            phone_number="+12345678901",
        )
        assert contact.email == "test@example.com"
        assert contact.phone_number == "+12345678901"
        assert contact.email_verified is False
        assert contact.phone_verified is False

    def test_contact_information_phone_validation(self):
        """Test phone number validation requires country code."""
        from shared.models.user import ContactInformation
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ContactInformation(
                email="test@example.com",
                phone_number="1234567890",  # Missing + prefix
            )

    def test_identity_document_creation(self):
        """Test identity document model creation."""
        from shared.models.user import IdentityDocument
        from datetime import date

        doc = IdentityDocument(
            document_type="passport",
            document_number="AB123456",
            issuing_country="US",
            expiry_date=date(2030, 12, 31),
        )
        assert doc.document_type == "passport"
        assert doc.document_number == "AB123456"
        assert doc.issuing_country == "US"

    def test_identity_document_expired_validation(self):
        """Test identity document rejects expired documents."""
        from shared.models.user import IdentityDocument
        from datetime import date
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="expired"):
            IdentityDocument(
                document_type="passport",
                document_number="AB123456",
                issuing_country="US",
                expiry_date=date(2020, 1, 1),  # Expired
            )

    def test_vehicle_registration_creation(self):
        """Test vehicle registration model creation."""
        from shared.models.user import VehicleRegistration

        vehicle = VehicleRegistration(
            registration_number="ABC123",
            vehicle_make="Toyota",
            vehicle_model="Camry",
            vehicle_year=2020,
            vehicle_color="Blue",
        )
        assert vehicle.registration_number == "ABC123"
        assert vehicle.vehicle_make == "Toyota"
        assert vehicle.vehicle_year == 2020

    def test_vehicle_registration_future_year_validation(self):
        """Test vehicle registration rejects future years."""
        from shared.models.user import VehicleRegistration
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="future"):
            VehicleRegistration(
                registration_number="ABC123",
                vehicle_make="Toyota",
                vehicle_model="Camry",
                vehicle_year=2050,  # Future year
                vehicle_color="Blue",
            )

    def test_insurance_information_creation(self):
        """Test insurance information model creation."""
        from shared.models.user import InsuranceInformation
        from datetime import date, timedelta

        insurance = InsuranceInformation(
            policy_number="POL123456",
            provider="State Farm",
            coverage_type="Full Coverage",
            expiry_date=date.today() + timedelta(days=365),
        )
        assert insurance.policy_number == "POL123456"
        assert insurance.provider == "State Farm"

    def test_insurance_expired_validation(self):
        """Test insurance rejects expired policies."""
        from shared.models.user import InsuranceInformation
        from datetime import date
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="expired"):
            InsuranceInformation(
                policy_number="POL123456",
                provider="State Farm",
                coverage_type="Full Coverage",
                expiry_date=date(2020, 1, 1),  # Expired
            )

    def test_customer_creation(self):
        """Test customer model creation with minimum age validation."""
        from shared.models.user import Customer, ContactInformation, IdentityDocument
        from shared.models.enums import VerificationStatus
        from datetime import date, timedelta

        customer = Customer(
            first_name="John",
            last_name="Doe",
            date_of_birth=date.today() - timedelta(days=365 * 25),  # 25 years old
            contact_info=ContactInformation(
                email="john@example.com",
                phone_number="+12345678901",
            ),
            government_id=IdentityDocument(
                document_type="passport",
                document_number="AB123456",
                issuing_country="US",
                expiry_date=date(2030, 12, 31),
            ),
        )
        assert customer.first_name == "John"
        assert customer.role.value == "customer"
        assert customer.verification_status == VerificationStatus.PENDING

    def test_customer_age_validation(self):
        """Test customer must be at least 18 years old."""
        from shared.models.user import Customer, ContactInformation, IdentityDocument
        from datetime import date, timedelta
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="18 years old"):
            Customer(
                first_name="John",
                last_name="Doe",
                date_of_birth=date.today() - timedelta(days=365 * 17),  # 17 years old
                contact_info=ContactInformation(
                    email="john@example.com",
                    phone_number="+12345678901",
                ),
                government_id=IdentityDocument(
                    document_type="passport",
                    document_number="AB123456",
                    issuing_country="US",
                    expiry_date=date(2030, 12, 31),
                ),
            )

    def test_driver_creation(self):
        """Test driver model creation with minimum age validation."""
        from shared.models.user import (
            Driver,
            ContactInformation,
            IdentityDocument,
            VehicleRegistration,
            InsuranceInformation,
        )
        from datetime import date, timedelta

        driver = Driver(
            first_name="Jane",
            last_name="Smith",
            date_of_birth=date.today() - timedelta(days=365 * 30),  # 30 years old
            contact_info=ContactInformation(
                email="jane@example.com",
                phone_number="+12345678901",
            ),
            government_id=IdentityDocument(
                document_type="passport",
                document_number="CD789012",
                issuing_country="US",
                expiry_date=date(2030, 12, 31),
            ),
            drivers_license=IdentityDocument(
                document_type="drivers_license",
                document_number="DL123456",
                issuing_country="US",
                expiry_date=date(2030, 12, 31),
            ),
            vehicle_registration=VehicleRegistration(
                registration_number="XYZ789",
                vehicle_make="Honda",
                vehicle_model="Accord",
                vehicle_year=2021,
                vehicle_color="Silver",
            ),
            insurance=InsuranceInformation(
                policy_number="INS789012",
                provider="Geico",
                coverage_type="Full Coverage",
                expiry_date=date.today() + timedelta(days=365),
            ),
        )
        assert driver.first_name == "Jane"
        assert driver.role.value == "driver"
        assert driver.total_trips == 0

    def test_driver_age_validation(self):
        """Test driver must be at least 21 years old."""
        from shared.models.user import (
            Driver,
            ContactInformation,
            IdentityDocument,
            VehicleRegistration,
            InsuranceInformation,
        )
        from datetime import date, timedelta
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="21 years old"):
            Driver(
                first_name="Jane",
                last_name="Smith",
                date_of_birth=date.today() - timedelta(days=365 * 20),  # 20 years old
                contact_info=ContactInformation(
                    email="jane@example.com",
                    phone_number="+12345678901",
                ),
                government_id=IdentityDocument(
                    document_type="passport",
                    document_number="CD789012",
                    issuing_country="US",
                    expiry_date=date(2030, 12, 31),
                ),
                drivers_license=IdentityDocument(
                    document_type="drivers_license",
                    document_number="DL123456",
                    issuing_country="US",
                    expiry_date=date(2030, 12, 31),
                ),
                vehicle_registration=VehicleRegistration(
                    registration_number="XYZ789",
                    vehicle_make="Honda",
                    vehicle_model="Accord",
                    vehicle_year=2021,
                    vehicle_color="Silver",
                ),
                insurance=InsuranceInformation(
                    policy_number="INS789012",
                    provider="Geico",
                    coverage_type="Full Coverage",
                    expiry_date=date.today() + timedelta(days=365),
                ),
            )

    def test_user_can_book_or_accept_trips(self):
        """Test user can only book/accept trips when verified and active."""
        from shared.models.user import Customer, ContactInformation, IdentityDocument
        from shared.models.enums import VerificationStatus
        from datetime import date, timedelta

        customer = Customer(
            first_name="John",
            last_name="Doe",
            date_of_birth=date.today() - timedelta(days=365 * 25),
            contact_info=ContactInformation(
                email="john@example.com",
                phone_number="+12345678901",
            ),
            government_id=IdentityDocument(
                document_type="passport",
                document_number="AB123456",
                issuing_country="US",
                expiry_date=date(2030, 12, 31),
            ),
        )

        # Pending verification - cannot book
        assert customer.can_book_or_accept_trips() is False

        # Verified - can book
        customer.verification_status = VerificationStatus.VERIFIED
        assert customer.can_book_or_accept_trips() is True

        # Inactive - cannot book
        customer.is_active = False
        assert customer.can_book_or_accept_trips() is False

    def test_driver_can_accept_trips(self):
        """Test driver can only accept trips when verified, active, available, and insured."""
        from shared.models.user import (
            Driver,
            ContactInformation,
            IdentityDocument,
            VehicleRegistration,
            InsuranceInformation,
        )
        from shared.models.enums import VerificationStatus
        from datetime import date, timedelta

        driver = Driver(
            first_name="Jane",
            last_name="Smith",
            date_of_birth=date.today() - timedelta(days=365 * 30),
            contact_info=ContactInformation(
                email="jane@example.com",
                phone_number="+12345678901",
            ),
            government_id=IdentityDocument(
                document_type="passport",
                document_number="CD789012",
                issuing_country="US",
                expiry_date=date(2030, 12, 31),
            ),
            drivers_license=IdentityDocument(
                document_type="drivers_license",
                document_number="DL123456",
                issuing_country="US",
                expiry_date=date(2030, 12, 31),
            ),
            vehicle_registration=VehicleRegistration(
                registration_number="XYZ789",
                vehicle_make="Honda",
                vehicle_model="Accord",
                vehicle_year=2021,
                vehicle_color="Silver",
            ),
            insurance=InsuranceInformation(
                policy_number="INS789012",
                provider="Geico",
                coverage_type="Full Coverage",
                expiry_date=date.today() + timedelta(days=365),
            ),
        )

        # Not verified, not available - cannot accept
        assert driver.can_accept_trips() is False

        # Verified but not available - cannot accept
        driver.verification_status = VerificationStatus.VERIFIED
        assert driver.can_accept_trips() is False

        # Verified and available - can accept
        driver.is_available = True
        assert driver.can_accept_trips() is True

    def test_driver_flagged_for_review(self):
        """Test driver is flagged when rating below 3.5 over 20 trips."""
        from shared.models.user import (
            Driver,
            ContactInformation,
            IdentityDocument,
            VehicleRegistration,
            InsuranceInformation,
        )
        from datetime import date, timedelta

        driver = Driver(
            first_name="Jane",
            last_name="Smith",
            date_of_birth=date.today() - timedelta(days=365 * 30),
            contact_info=ContactInformation(
                email="jane@example.com",
                phone_number="+12345678901",
            ),
            government_id=IdentityDocument(
                document_type="passport",
                document_number="CD789012",
                issuing_country="US",
                expiry_date=date(2030, 12, 31),
            ),
            drivers_license=IdentityDocument(
                document_type="drivers_license",
                document_number="DL123456",
                issuing_country="US",
                expiry_date=date(2030, 12, 31),
            ),
            vehicle_registration=VehicleRegistration(
                registration_number="XYZ789",
                vehicle_make="Honda",
                vehicle_model="Accord",
                vehicle_year=2021,
                vehicle_color="Silver",
            ),
            insurance=InsuranceInformation(
                policy_number="INS789012",
                provider="Geico",
                coverage_type="Full Coverage",
                expiry_date=date.today() + timedelta(days=365),
            ),
        )

        # Less than 20 trips - not flagged
        driver.total_trips = 15
        driver.average_rating = 3.0
        assert driver.is_flagged_for_review() is False

        # 20+ trips with low rating - flagged
        driver.total_trips = 25
        driver.average_rating = 3.2
        assert driver.is_flagged_for_review() is True

        # 20+ trips with good rating - not flagged
        driver.average_rating = 4.5
        assert driver.is_flagged_for_review() is False



class TestBookingModels:
    """Test booking and trip models."""

    def test_location_creation(self):
        """Test location model creation."""
        from shared.models.booking import Location

        location = Location(
            latitude=37.7749,
            longitude=-122.4194,
            address="123 Main St, San Francisco, CA",
            landmark="Near City Hall",
        )
        assert location.latitude == 37.7749
        assert location.longitude == -122.4194
        assert location.address == "123 Main St, San Francisco, CA"

    def test_location_coordinate_validation(self):
        """Test location validates coordinate bounds."""
        from shared.models.booking import Location
        from pydantic import ValidationError

        # Invalid latitude
        with pytest.raises(ValidationError):
            Location(latitude=91.0, longitude=0.0)

        # Invalid longitude
        with pytest.raises(ValidationError):
            Location(latitude=0.0, longitude=181.0)

    def test_parcel_details_creation(self):
        """Test parcel details model creation."""
        from shared.models.booking import ParcelDetails
        from shared.models.enums import ParcelSize

        parcel = ParcelDetails(
            size=ParcelSize.MEDIUM,
            weight_kg=15.5,
            description="Electronics package",
            recipient_name="Jane Doe",
            recipient_phone="+12345678901",
        )
        assert parcel.size == ParcelSize.MEDIUM
        assert parcel.weight_kg == 15.5
        assert parcel.recipient_name == "Jane Doe"

    def test_parcel_weight_validation(self):
        """Test parcel weight cannot exceed 50kg."""
        from shared.models.booking import ParcelDetails
        from shared.models.enums import ParcelSize
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="less than or equal to 50"):
            ParcelDetails(
                size=ParcelSize.LARGE,
                weight_kg=55.0,  # Exceeds limit
                description="Heavy package",
                recipient_name="Jane Doe",
                recipient_phone="+12345678901",
            )

    def test_vehicle_creation(self):
        """Test vehicle model creation."""
        from shared.models.booking import Vehicle
        from shared.models.enums import VehicleModel

        vehicle = Vehicle(
            model=VehicleModel.STANDARD,
            registration_number="ABC123",
            make="Toyota",
            model_name="Camry",
            year=2020,
            color="Blue",
            capacity=4,
        )
        assert vehicle.model == VehicleModel.STANDARD
        assert vehicle.make == "Toyota"
        assert vehicle.capacity == 4

    def test_vehicle_year_validation(self):
        """Test vehicle year cannot be in the future."""
        from shared.models.booking import Vehicle
        from shared.models.enums import VehicleModel
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="future"):
            Vehicle(
                model=VehicleModel.STANDARD,
                registration_number="ABC123",
                make="Toyota",
                model_name="Camry",
                year=2050,  # Future year
                color="Blue",
                capacity=4,
            )

    def test_booking_creation_ride(self):
        """Test booking creation for ride."""
        from shared.models.booking import Booking, Location
        from shared.models.enums import BookingStatus, TripType, VehicleModel

        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=25.50,
        )
        assert booking.customer_id == "customer123"
        assert booking.status == BookingStatus.PENDING
        assert booking.trip_type == TripType.RIDE
        assert booking.parcel_details is None

    def test_booking_creation_parcel(self):
        """Test booking creation for parcel delivery."""
        from shared.models.booking import Booking, Location, ParcelDetails
        from shared.models.enums import BookingStatus, TripType, VehicleModel, ParcelSize

        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.PARCEL,
            vehicle_model=VehicleModel.ECONOMY,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=15.00,
            parcel_details=ParcelDetails(
                size=ParcelSize.SMALL,
                weight_kg=5.0,
                description="Documents",
                recipient_name="John Doe",
                recipient_phone="+12345678901",
            ),
        )
        assert booking.trip_type == TripType.PARCEL
        assert booking.parcel_details is not None
        assert booking.parcel_details.size == ParcelSize.SMALL

    def test_booking_parcel_validation(self):
        """Test booking requires parcel details for parcel deliveries."""
        from shared.models.booking import Booking, Location
        from shared.models.enums import TripType, VehicleModel
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="Parcel details are required"):
            Booking(
                customer_id="customer123",
                trip_type=TripType.PARCEL,
                vehicle_model=VehicleModel.ECONOMY,
                pickup_location=Location(latitude=37.7749, longitude=-122.4194),
                dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
                estimated_price=15.00,
                # Missing parcel_details
            )

    def test_booking_state_transitions(self):
        """Test booking state machine transitions."""
        from shared.models.booking import Booking, Location
        from shared.models.enums import BookingStatus, TripType, VehicleModel

        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=25.50,
        )

        # Valid transition: PENDING -> CONFIRMED
        assert booking.can_transition_to(BookingStatus.CONFIRMED)
        booking.transition_to(BookingStatus.CONFIRMED)
        assert booking.status == BookingStatus.CONFIRMED
        assert booking.confirmed_at is not None

        # Valid transition: CONFIRMED -> ACTIVE
        assert booking.can_transition_to(BookingStatus.ACTIVE)
        booking.transition_to(BookingStatus.ACTIVE)
        assert booking.status == BookingStatus.ACTIVE
        assert booking.started_at is not None

        # Valid transition: ACTIVE -> COMPLETED
        assert booking.can_transition_to(BookingStatus.COMPLETED)
        booking.transition_to(BookingStatus.COMPLETED)
        assert booking.status == BookingStatus.COMPLETED
        assert booking.completed_at is not None

        # Invalid transition: COMPLETED -> ACTIVE (terminal state)
        assert not booking.can_transition_to(BookingStatus.ACTIVE)

    def test_booking_cancellation(self):
        """Test booking can be cancelled with reason."""
        from shared.models.booking import Booking, Location
        from shared.models.enums import BookingStatus, TripType, VehicleModel

        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=25.50,
        )

        # Can cancel from PENDING
        assert booking.can_transition_to(BookingStatus.CANCELLED)
        booking.transition_to(BookingStatus.CANCELLED, reason="Customer changed plans")
        assert booking.status == BookingStatus.CANCELLED
        assert booking.cancelled_at is not None
        assert booking.cancellation_reason == "Customer changed plans"

    def test_booking_invalid_transition(self):
        """Test booking rejects invalid state transitions."""
        from shared.models.booking import Booking, Location
        from shared.models.enums import BookingStatus, TripType, VehicleModel

        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=25.50,
        )

        # Invalid transition: PENDING -> ACTIVE (must go through CONFIRMED)
        with pytest.raises(ValueError, match="Invalid status transition"):
            booking.transition_to(BookingStatus.ACTIVE)

    def test_booking_assign_driver(self):
        """Test driver assignment to booking."""
        from shared.models.booking import Booking, Location
        from shared.models.enums import TripType, VehicleModel

        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=25.50,
        )

        booking.assign_driver("driver456")
        assert booking.driver_id == "driver456"

    def test_booking_is_active(self):
        """Test booking active status check."""
        from shared.models.booking import Booking, Location
        from shared.models.enums import BookingStatus, TripType, VehicleModel

        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=25.50,
        )

        assert not booking.is_active()
        booking.transition_to(BookingStatus.CONFIRMED)
        assert booking.is_active()
        booking.transition_to(BookingStatus.ACTIVE)
        assert booking.is_active()
        booking.transition_to(BookingStatus.COMPLETED)
        assert not booking.is_active()

    def test_booking_is_terminal(self):
        """Test booking terminal status check."""
        from shared.models.booking import Booking, Location
        from shared.models.enums import BookingStatus, TripType, VehicleModel

        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=25.50,
        )

        assert not booking.is_terminal()
        booking.transition_to(BookingStatus.CONFIRMED)
        assert not booking.is_terminal()
        booking.transition_to(BookingStatus.ACTIVE)
        assert not booking.is_terminal()
        booking.transition_to(BookingStatus.COMPLETED)
        assert booking.is_terminal()

    def test_trip_creation(self):
        """Test trip model creation."""
        from shared.models.booking import Trip, Location, Vehicle
        from shared.models.enums import TripType, VehicleModel
        from datetime import datetime, timedelta

        start_time = datetime.utcnow()
        end_time = start_time + timedelta(minutes=30)

        trip = Trip(
            booking_id="booking123",
            customer_id="customer123",
            driver_id="driver456",
            trip_type=TripType.RIDE,
            vehicle=Vehicle(
                model=VehicleModel.STANDARD,
                registration_number="ABC123",
                make="Toyota",
                model_name="Camry",
                year=2020,
                color="Blue",
                capacity=4,
            ),
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            distance_km=10.5,
            duration_minutes=30,
            started_at=start_time,
            completed_at=end_time,
            base_fare=5.0,
            distance_fare=10.5,
            time_fare=7.5,
            total_fare=23.0,
            currency="USD",
            payment_method="credit_card",
        )
        assert trip.customer_id == "customer123"
        assert trip.driver_id == "driver456"
        assert trip.distance_km == 10.5
        assert trip.total_fare == 23.0

    def test_trip_parcel_validation(self):
        """Test trip requires parcel details for parcel deliveries."""
        from shared.models.booking import Trip, Location, Vehicle
        from shared.models.enums import TripType, VehicleModel
        from datetime import datetime, timedelta
        from pydantic import ValidationError

        start_time = datetime.utcnow()
        end_time = start_time + timedelta(minutes=30)

        with pytest.raises(ValidationError, match="Parcel details are required"):
            Trip(
                booking_id="booking123",
                customer_id="customer123",
                driver_id="driver456",
                trip_type=TripType.PARCEL,  # Parcel type
                vehicle=Vehicle(
                    model=VehicleModel.ECONOMY,
                    registration_number="ABC123",
                    make="Toyota",
                    model_name="Camry",
                    year=2020,
                    color="Blue",
                    capacity=4,
                ),
                pickup_location=Location(latitude=37.7749, longitude=-122.4194),
                dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
                distance_km=10.5,
                duration_minutes=30,
                started_at=start_time,
                completed_at=end_time,
                base_fare=5.0,
                distance_fare=10.5,
                time_fare=7.5,
                total_fare=23.0,
                currency="USD",
                payment_method="credit_card",
                # Missing parcel_details
            )

    def test_trip_time_validation(self):
        """Test trip completion time must be after start time."""
        from shared.models.booking import Trip, Location, Vehicle
        from shared.models.enums import TripType, VehicleModel
        from datetime import datetime, timedelta
        from pydantic import ValidationError

        start_time = datetime.utcnow()
        end_time = start_time - timedelta(minutes=30)  # Before start time

        with pytest.raises(ValidationError, match="completion time must be after start time"):
            Trip(
                booking_id="booking123",
                customer_id="customer123",
                driver_id="driver456",
                trip_type=TripType.RIDE,
                vehicle=Vehicle(
                    model=VehicleModel.STANDARD,
                    registration_number="ABC123",
                    make="Toyota",
                    model_name="Camry",
                    year=2020,
                    color="Blue",
                    capacity=4,
                ),
                pickup_location=Location(latitude=37.7749, longitude=-122.4194),
                dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
                distance_km=10.5,
                duration_minutes=30,
                started_at=start_time,
                completed_at=end_time,  # Invalid
                base_fare=5.0,
                distance_fare=10.5,
                time_fare=7.5,
                total_fare=23.0,
                currency="USD",
                payment_method="credit_card",
            )

    def test_trip_calculate_total_fare(self):
        """Test trip fare calculation with surge multiplier."""
        from shared.models.booking import Trip, Location, Vehicle
        from shared.models.enums import TripType, VehicleModel
        from datetime import datetime, timedelta

        start_time = datetime.utcnow()
        end_time = start_time + timedelta(minutes=30)

        trip = Trip(
            booking_id="booking123",
            customer_id="customer123",
            driver_id="driver456",
            trip_type=TripType.RIDE,
            vehicle=Vehicle(
                model=VehicleModel.STANDARD,
                registration_number="ABC123",
                make="Toyota",
                model_name="Camry",
                year=2020,
                color="Blue",
                capacity=4,
            ),
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            distance_km=10.5,
            duration_minutes=30,
            started_at=start_time,
            completed_at=end_time,
            base_fare=5.0,
            distance_fare=10.0,
            time_fare=5.0,
            surge_multiplier=1.5,
            total_fare=30.0,
            currency="USD",
            payment_method="credit_card",
        )

        calculated_fare = trip.calculate_total_fare()
        assert calculated_fare == 30.0  # (5 + 10 + 5) * 1.5

    def test_trip_get_duration_from_timestamps(self):
        """Test trip duration calculation from timestamps."""
        from shared.models.booking import Trip, Location, Vehicle
        from shared.models.enums import TripType, VehicleModel
        from datetime import datetime, timedelta

        start_time = datetime.utcnow()
        end_time = start_time + timedelta(minutes=45)

        trip = Trip(
            booking_id="booking123",
            customer_id="customer123",
            driver_id="driver456",
            trip_type=TripType.RIDE,
            vehicle=Vehicle(
                model=VehicleModel.STANDARD,
                registration_number="ABC123",
                make="Toyota",
                model_name="Camry",
                year=2020,
                color="Blue",
                capacity=4,
            ),
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            distance_km=10.5,
            duration_minutes=45,
            started_at=start_time,
            completed_at=end_time,
            base_fare=5.0,
            distance_fare=10.5,
            time_fare=7.5,
            total_fare=23.0,
            currency="USD",
            payment_method="credit_card",
        )

        calculated_duration = trip.get_duration_from_timestamps()
        assert calculated_duration == 45
