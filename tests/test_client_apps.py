"""Tests for the client application server.

Validates health check, static file serving, and SPA routes.
"""

import pytest
from fastapi.testclient import TestClient

from clients.main import app

client = TestClient(app)


class TestHealthCheck:
    """Health check endpoint tests."""

    def test_health_returns_200(self):
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_returns_status(self):
        response = client.get("/health")
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "client-server"


class TestSPARoutes:
    """SPA route tests - each route serves the correct HTML file."""

    def test_index_serves_customer(self):
        response = client.get("/")
        assert response.status_code == 200
        assert "Customer Login" in response.text

    def test_customer_route(self):
        response = client.get("/customer")
        assert response.status_code == 200
        assert "Customer Login" in response.text
        assert "Book a Ride" in response.text

    def test_driver_route(self):
        response = client.get("/driver")
        assert response.status_code == 200
        assert "Driver Login" in response.text
        assert "Available Trips" in response.text

    def test_admin_route(self):
        response = client.get("/admin")
        assert response.status_code == 200
        assert "Admin Dashboard" in response.text
        assert "User Management" in response.text


class TestStaticFiles:
    """Static file serving tests."""

    def test_shared_css(self):
        response = client.get("/static/shared.css")
        assert response.status_code == 200
        assert "text/css" in response.headers["content-type"]
        assert "--primary" in response.text

    def test_shared_js(self):
        response = client.get("/static/shared.js")
        assert response.status_code == 200
        assert "application/javascript" in response.headers["content-type"] or "text/javascript" in response.headers["content-type"]
        assert "apiFetch" in response.text

    def test_nonexistent_static_returns_404(self):
        response = client.get("/static/nonexistent.xyz")
        assert response.status_code == 404


class TestCustomerAppContent:
    """Verify customer app has all required sections."""

    def test_has_booking_section(self):
        response = client.get("/customer")
        assert "sec-book" in response.text
        assert "Vehicle Type" in response.text

    def test_has_parcel_section(self):
        response = client.get("/customer")
        assert "sec-parcel" in response.text
        assert "Send a Parcel" in response.text

    def test_has_tracking_section(self):
        response = client.get("/customer")
        assert "sec-track" in response.text
        assert "Live Trip Tracking" in response.text

    def test_has_rating_section(self):
        response = client.get("/customer")
        assert "sec-rate" in response.text
        assert "Rate Your Trip" in response.text

    def test_has_history_section(self):
        response = client.get("/customer")
        assert "sec-history" in response.text
        assert "Trip History" in response.text

    def test_has_lost_items_section(self):
        response = client.get("/customer")
        assert "sec-lost" in response.text
        assert "Report Lost Item" in response.text

    def test_has_emergency_button(self):
        response = client.get("/customer")
        assert "emergency-btn" in response.text
        assert "SOS" in response.text


class TestDriverAppContent:
    """Verify driver app has all required sections."""

    def test_has_trip_acceptance(self):
        response = client.get("/driver")
        assert "sec-trips" in response.text
        assert "Available Trips" in response.text

    def test_has_verification_upload(self):
        response = client.get("/driver")
        assert "sec-verify" in response.text
        assert "Document Verification" in response.text

    def test_has_navigation(self):
        response = client.get("/driver")
        assert "sec-nav" in response.text
        assert "Route Navigation" in response.text

    def test_has_dashcam(self):
        response = client.get("/driver")
        assert "sec-dashcam" in response.text
        assert "Dashcam Control" in response.text

    def test_has_earnings(self):
        response = client.get("/driver")
        assert "sec-earnings" in response.text
        assert "Earnings Overview" in response.text

    def test_has_found_items(self):
        response = client.get("/driver")
        assert "sec-lost" in response.text
        assert "Report Found Item" in response.text

    def test_has_emergency_button(self):
        response = client.get("/driver")
        assert "emergency-btn" in response.text


class TestAdminAppContent:
    """Verify admin dashboard has all required sections."""

    def test_has_user_management(self):
        response = client.get("/admin")
        assert "sec-users" in response.text
        assert "User Management" in response.text

    def test_has_verification_review(self):
        response = client.get("/admin")
        assert "sec-verify" in response.text
        assert "Pending Verifications" in response.text

    def test_has_compliance(self):
        response = client.get("/admin")
        assert "sec-compliance" in response.text
        assert "Compliance Overview" in response.text

    def test_has_dashcam_review(self):
        response = client.get("/admin")
        assert "sec-dashcam" in response.text
        assert "Dashcam Footage Review" in response.text

    def test_has_emergency_management(self):
        response = client.get("/admin")
        assert "sec-emergency" in response.text
        assert "Active Emergencies" in response.text

    def test_has_analytics(self):
        response = client.get("/admin")
        assert "sec-analytics" in response.text
        assert "Platform Analytics" in response.text
