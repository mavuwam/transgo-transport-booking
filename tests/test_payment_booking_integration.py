"""Integration tests for payment and booking models."""

import pytest
from datetime import datetime, timedelta

from shared.models.booking import Booking, Location
from shared.models.payment import Payment, Transaction, ExchangeRate
from shared.models.enums import BookingStatus, TripType, VehicleModel


class TestPaymentBookingIntegration:
    """Test integration between payment and booking models."""

    def test_booking_to_payment_flow(self):
        """Test creating a payment from a booking."""
        # Create a booking
        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=25.50,
        )
        
        # Assign driver and confirm booking
        booking.assign_driver("driver456")
        booking.transition_to(BookingStatus.CONFIRMED)
        
        # Create payment for the booking
        payment = Payment(
            booking_id=booking.id or "booking123",
            customer_id=booking.customer_id,
            currency="USD",
            amount=booking.estimated_price,
            base_fare=10.0,
            distance_fare=12.0,
            time_fare=3.5,
            payment_method="card",
        )
        
        assert payment.booking_id == (booking.id or "booking123")
        assert payment.customer_id == booking.customer_id
        assert payment.amount == booking.estimated_price

    def test_multi_currency_booking_payment(self):
        """Test booking with payment in different currency."""
        # Create a booking with estimated price in EUR
        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.PREMIUM,
            pickup_location=Location(latitude=48.8566, longitude=2.3522),  # Paris
            dropoff_location=Location(latitude=48.8738, longitude=2.2950),
            estimated_price=35.0,
        )
        
        # Create payment in EUR
        payment = Payment(
            booking_id="booking123",
            customer_id=booking.customer_id,
            currency="EUR",
            amount=35.0,
            base_fare=15.0,
            distance_fare=15.0,
            time_fare=5.0,
            payment_method="card",
        )
        
        # Process payment
        payment.authorize()
        payment.capture()
        
        # Create exchange rate
        exchange_rate = ExchangeRate(
            from_currency="EUR",
            to_currency="USD",
            rate=1.1765,
        )
        
        # Create transaction with dual currency
        transaction = Transaction(
            booking_id="booking123",
            customer_id=booking.customer_id,
            driver_id="driver456",
            local_currency=payment.currency,
            local_amount=payment.amount,
            base_currency="USD",
            base_amount=exchange_rate.convert(payment.amount),
            exchange_rate=exchange_rate.rate,
            exchange_rate_timestamp=exchange_rate.fetched_at,
            payment_method=payment.payment_method,
            payment_gateway="stripe",
        )
        
        transaction.mark_completed()
        
        # Verify transaction
        assert transaction.local_currency == "EUR"
        assert transaction.local_amount == 35.0
        assert transaction.base_currency == "USD"
        assert abs(transaction.base_amount - 41.18) < 0.01  # 35 * 1.1765
        assert transaction.verify_dual_currency_consistency()

    def test_all_supported_currencies_with_bookings(self):
        """Test that bookings can be paid in all supported currencies."""
        currencies = ["USD", "EUR", "GBP", "JPY", "CNY", "INR", "AUD", "CAD", "BRL", "MXN"]
        
        for currency in currencies:
            booking = Booking(
                customer_id="customer123",
                trip_type=TripType.RIDE,
                vehicle_model=VehicleModel.ECONOMY,
                pickup_location=Location(latitude=0.0, longitude=0.0),
                dropoff_location=Location(latitude=1.0, longitude=1.0),
                estimated_price=20.0,
            )
            
            payment = Payment(
                booking_id="booking123",
                customer_id=booking.customer_id,
                currency=currency,
                amount=20.0,
                payment_method="card",
            )
            
            assert payment.currency == currency

    def test_payment_lifecycle_with_booking(self):
        """Test complete payment lifecycle tied to booking."""
        # Create booking
        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=30.0,
        )
        
        # Booking confirmed
        booking.transition_to(BookingStatus.CONFIRMED)
        
        # Create and authorize payment
        payment = Payment(
            booking_id="booking123",
            customer_id=booking.customer_id,
            currency="USD",
            amount=30.0,
            payment_method="card",
        )
        payment.authorize()
        
        # Trip starts
        booking.transition_to(BookingStatus.ACTIVE)
        
        # Trip completes
        booking.transition_to(BookingStatus.COMPLETED)
        
        # Capture payment
        payment.capture()
        
        # Create transaction record
        transaction = Transaction(
            booking_id="booking123",
            customer_id=booking.customer_id,
            driver_id="driver456",
            local_currency="USD",
            local_amount=30.0,
            base_currency="USD",
            base_amount=30.0,
            exchange_rate=1.0,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
        )
        transaction.mark_completed()
        
        # Verify final states
        assert booking.status == BookingStatus.COMPLETED
        assert payment.status == "captured"
        assert transaction.status == "completed"

    def test_cancelled_booking_refund(self):
        """Test refund flow when booking is cancelled."""
        # Create and confirm booking
        booking = Booking(
            customer_id="customer123",
            trip_type=TripType.RIDE,
            vehicle_model=VehicleModel.STANDARD,
            pickup_location=Location(latitude=37.7749, longitude=-122.4194),
            dropoff_location=Location(latitude=37.8044, longitude=-122.2712),
            estimated_price=25.0,
        )
        booking.transition_to(BookingStatus.CONFIRMED)
        
        # Create and capture payment
        payment = Payment(
            booking_id="booking123",
            customer_id=booking.customer_id,
            currency="USD",
            amount=25.0,
            payment_method="card",
        )
        payment.authorize()
        payment.capture()
        
        # Create transaction
        transaction = Transaction(
            booking_id="booking123",
            customer_id=booking.customer_id,
            local_currency="USD",
            local_amount=25.0,
            base_currency="USD",
            base_amount=25.0,
            exchange_rate=1.0,
            exchange_rate_timestamp=datetime.utcnow(),
            payment_method="card",
            payment_gateway="stripe",
        )
        transaction.mark_completed()
        
        # Cancel booking
        booking.transition_to(BookingStatus.CANCELLED, reason="Customer request")
        
        # Refund payment and transaction
        payment.refund()
        transaction.mark_refunded()
        
        # Verify final states
        assert booking.status == BookingStatus.CANCELLED
        assert payment.status == "refunded"
        assert transaction.status == "refunded"
