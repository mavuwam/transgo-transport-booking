"""Tests for the monitoring and observability module."""

import time
import pytest
from unittest.mock import MagicMock

from shared.monitoring.metrics import Counter, Histogram, Gauge, MetricsCollector
from shared.monitoring.tracing import (
    TracingManager, Span, SpanStatus,
    get_correlation_id, set_correlation_id,
)
from shared.monitoring.alerts import (
    AlertManager, AlertRule, AlertSeverity, AlertState,
    create_error_rate_rule, create_service_health_rule,
    create_compliance_violation_rule,
)


# ============================================================
# Metrics Tests
# ============================================================

class TestCounter:
    """Tests for Counter metric."""

    def test_counter_increment(self):
        counter = Counter("test_counter", "A test counter")
        counter.inc()
        assert counter.get() == 1.0
        counter.inc(5.0)
        assert counter.get() == 6.0

    def test_counter_rejects_negative(self):
        counter = Counter("test_counter")
        with pytest.raises(ValueError):
            counter.inc(-1.0)

    def test_counter_with_labels(self):
        counter = Counter("test_counter", labels=["method", "status"])
        counter.inc(labels={"method": "GET", "status": "200"})
        counter.inc(labels={"method": "POST", "status": "201"})
        counter.inc(labels={"method": "GET", "status": "200"})
        assert counter.get(labels={"method": "GET", "status": "200"}) == 2.0
        assert counter.get(labels={"method": "POST", "status": "201"}) == 1.0

    def test_counter_reset(self):
        counter = Counter("test_counter")
        counter.inc(10.0)
        counter.reset()
        assert counter.get() == 0.0


class TestHistogram:
    """Tests for Histogram metric."""

    def test_histogram_observe(self):
        hist = Histogram("test_hist", "A test histogram")
        hist.observe(0.5)
        hist.observe(1.5)
        hist.observe(2.5)
        assert hist.get_count() == 3
        assert hist.get_sum() == 4.5

    def test_histogram_average(self):
        hist = Histogram("test_hist")
        hist.observe(2.0)
        hist.observe(4.0)
        assert hist.get_average() == 3.0

    def test_histogram_empty_average(self):
        hist = Histogram("test_hist")
        assert hist.get_average() == 0.0

    def test_histogram_with_labels(self):
        hist = Histogram("test_hist", labels=["path"])
        hist.observe(1.0, labels={"path": "/api"})
        hist.observe(2.0, labels={"path": "/api"})
        hist.observe(3.0, labels={"path": "/health"})
        assert hist.get_count(labels={"path": "/api"}) == 2
        assert hist.get_count(labels={"path": "/health"}) == 1

    def test_histogram_reset(self):
        hist = Histogram("test_hist")
        hist.observe(1.0)
        hist.reset()
        assert hist.get_count() == 0
        assert hist.get_sum() == 0.0


class TestGauge:
    """Tests for Gauge metric."""

    def test_gauge_set(self):
        gauge = Gauge("test_gauge")
        gauge.set(42.0)
        assert gauge.get() == 42.0

    def test_gauge_inc_dec(self):
        gauge = Gauge("test_gauge")
        gauge.inc()
        gauge.inc()
        gauge.dec()
        assert gauge.get() == 1.0

    def test_gauge_with_labels(self):
        gauge = Gauge("test_gauge", labels=["service"])
        gauge.set(1.0, labels={"service": "booking"})
        gauge.set(0.0, labels={"service": "payment"})
        assert gauge.get(labels={"service": "booking"}) == 1.0
        assert gauge.get(labels={"service": "payment"}) == 0.0

    def test_gauge_reset(self):
        gauge = Gauge("test_gauge")
        gauge.set(100.0)
        gauge.reset()
        assert gauge.get() == 0.0


class TestMetricsCollector:
    """Tests for MetricsCollector registry."""

    def test_collector_creates_default_metrics(self):
        collector = MetricsCollector("test_service")
        assert collector.request_count is not None
        assert collector.request_duration is not None
        assert collector.active_requests is not None

    def test_collector_registers_custom_counter(self):
        collector = MetricsCollector("test_service")
        booking_counter = collector.counter("bookings_total", "Total bookings", labels=["status"])
        booking_counter.inc(labels={"status": "success"})
        assert booking_counter.get(labels={"status": "success"}) == 1.0

    def test_collector_returns_same_metric(self):
        collector = MetricsCollector("test_service")
        c1 = collector.counter("my_counter")
        c2 = collector.counter("my_counter")
        assert c1 is c2

    def test_export_metrics_format(self):
        collector = MetricsCollector("test_svc")
        counter = collector.counter("requests", "Total requests")
        counter.inc(5.0)
        output = collector.export_metrics()
        assert "# HELP test_svc_requests Total requests" in output
        assert "# TYPE test_svc_requests counter" in output
        assert "5.0" in output

    def test_reset_all(self):
        collector = MetricsCollector("test_svc")
        collector.request_count.inc(labels={"method": "GET", "path": "/", "status_code": "200"})
        collector.active_requests.set(5.0)
        collector.reset_all()
        assert collector.request_count.get(labels={"method": "GET", "path": "/", "status_code": "200"}) == 0.0
        assert collector.active_requests.get() == 0.0


# ============================================================
# Tracing Tests
# ============================================================

class TestSpan:
    """Tests for Span."""

    def test_span_creation(self):
        span = Span(name="test-op", trace_id="trace-123", service_name="booking")
        assert span.name == "test-op"
        assert span.trace_id == "trace-123"
        assert span.span_id is not None
        assert span.status == SpanStatus.UNSET

    def test_span_attributes(self):
        span = Span(name="test", trace_id="t1")
        span.set_attribute("http.method", "GET")
        span.set_attribute("http.status_code", 200)
        assert span.attributes["http.method"] == "GET"
        assert span.attributes["http.status_code"] == 200

    def test_span_events(self):
        span = Span(name="test", trace_id="t1")
        span.add_event("exception", {"type": "ValueError", "message": "bad input"})
        assert len(span.events) == 1
        assert span.events[0]["name"] == "exception"

    def test_span_end(self):
        span = Span(name="test", trace_id="t1")
        span.end()
        assert span.end_time is not None
        assert span.status == SpanStatus.OK
        assert span.duration_ms >= 0

    def test_span_error_status(self):
        span = Span(name="test", trace_id="t1")
        span.set_status(SpanStatus.ERROR, "something failed")
        span.end()
        assert span.status == SpanStatus.ERROR

    def test_span_to_dict(self):
        span = Span(name="test", trace_id="t1", service_name="svc")
        span.set_attribute("key", "value")
        span.end()
        d = span.to_dict()
        assert d["trace_id"] == "t1"
        assert d["name"] == "test"
        assert d["service_name"] == "svc"
        assert d["status"] == "ok"
        assert d["attributes"]["key"] == "value"


class TestTracingManager:
    """Tests for TracingManager."""

    def setup_method(self):
        self.tracer = TracingManager("test-service")
        self.tracer.clear()

    def test_start_trace(self):
        span = self.tracer.start_trace("root-operation")
        assert span.trace_id is not None
        assert span.service_name == "test-service"
        assert self.tracer.get_current_trace_id() == span.trace_id

    def test_start_trace_with_existing_id(self):
        span = self.tracer.start_trace("op", trace_id="existing-trace-id")
        assert span.trace_id == "existing-trace-id"

    def test_child_span(self):
        root = self.tracer.start_trace("root")
        child = self.tracer.start_span("child-op")
        assert child.trace_id == root.trace_id
        assert child.parent_span_id == root.span_id

    def test_get_trace(self):
        root = self.tracer.start_trace("root")
        child = self.tracer.start_span("child")
        spans = self.tracer.get_trace(root.trace_id)
        assert len(spans) == 2

    def test_inject_headers(self):
        self.tracer.start_trace("op")
        headers = self.tracer.inject_headers()
        assert "X-Trace-ID" in headers
        assert "X-Span-ID" in headers
        assert headers["X-Service-Name"] == "test-service"

    def test_extract_headers(self):
        headers = {
            "X-Trace-ID": "trace-abc",
            "X-Span-ID": "span-def",
            "X-Service-Name": "gateway",
        }
        ctx = TracingManager.extract_headers(headers)
        assert ctx["trace_id"] == "trace-abc"
        assert ctx["parent_span_id"] == "span-def"
        assert ctx["source_service"] == "gateway"

    def test_trace_eviction(self):
        tracer = TracingManager("svc", max_traces=3)
        tracer.clear()
        for i in range(5):
            tracer.start_trace(f"op-{i}", trace_id=f"trace-{i}")
        assert tracer.get_trace_count() == 3

    def test_correlation_id_helpers(self):
        set_correlation_id("my-correlation-id")
        assert get_correlation_id() == "my-correlation-id"
        # Clean up
        self.tracer.clear()

    def test_end_span_restores_parent(self):
        root = self.tracer.start_trace("root")
        child = self.tracer.start_span("child")
        self.tracer.end_span(child)
        assert self.tracer.get_current_span_id() == root.span_id


# ============================================================
# Alerts Tests
# ============================================================

class TestAlertManager:
    """Tests for AlertManager."""

    def setup_method(self):
        self.manager = AlertManager("test-service")

    def test_register_and_evaluate_firing(self):
        rule = AlertRule(
            name="always_fire",
            description="Always fires",
            severity=AlertSeverity.CRITICAL,
            condition=lambda: True,
            cooldown_seconds=0,
        )
        self.manager.register_rule(rule)
        alerts = self.manager.evaluate()
        assert len(alerts) == 1
        assert alerts[0].state == AlertState.FIRING
        assert alerts[0].severity == AlertSeverity.CRITICAL

    def test_evaluate_ok(self):
        rule = AlertRule(
            name="never_fire",
            description="Never fires",
            severity=AlertSeverity.WARNING,
            condition=lambda: False,
            cooldown_seconds=0,
        )
        self.manager.register_rule(rule)
        alerts = self.manager.evaluate()
        assert len(alerts) == 0

    def test_alert_resolution(self):
        fired = [True]
        rule = AlertRule(
            name="toggle_rule",
            description="Toggleable",
            severity=AlertSeverity.WARNING,
            condition=lambda: fired[0],
            cooldown_seconds=0,
        )
        self.manager.register_rule(rule)

        # Fire
        self.manager.evaluate()
        assert self.manager.is_firing("toggle_rule")

        # Resolve
        fired[0] = False
        alerts = self.manager.evaluate()
        assert not self.manager.is_firing("toggle_rule")
        assert any(a.state == AlertState.RESOLVED for a in alerts)

    def test_cooldown_prevents_refiring(self):
        rule = AlertRule(
            name="cooldown_rule",
            description="Has cooldown",
            severity=AlertSeverity.INFO,
            condition=lambda: True,
            cooldown_seconds=9999,
        )
        self.manager.register_rule(rule)

        # First evaluation fires
        alerts1 = self.manager.evaluate()
        assert len(alerts1) == 1

        # Resolve it first
        self.manager._active_alerts.clear()

        # Second evaluation within cooldown should not fire
        alerts2 = self.manager.evaluate()
        assert len(alerts2) == 0

    def test_handler_notification(self):
        received = []
        self.manager.add_handler(lambda alert: received.append(alert))

        rule = AlertRule(
            name="notify_rule",
            description="Notifies",
            severity=AlertSeverity.CRITICAL,
            condition=lambda: True,
            cooldown_seconds=0,
        )
        self.manager.register_rule(rule)
        self.manager.evaluate()
        assert len(received) == 1
        assert received[0].rule_name == "notify_rule"

    def test_get_active_alerts(self):
        rule = AlertRule(
            name="active_rule",
            description="Active",
            severity=AlertSeverity.WARNING,
            condition=lambda: True,
            cooldown_seconds=0,
        )
        self.manager.register_rule(rule)
        self.manager.evaluate()
        active = self.manager.get_active_alerts()
        assert len(active) == 1

    def test_alert_history(self):
        rule = AlertRule(
            name="history_rule",
            description="History",
            severity=AlertSeverity.INFO,
            condition=lambda: True,
            cooldown_seconds=0,
        )
        self.manager.register_rule(rule)
        self.manager.evaluate()
        history = self.manager.get_alert_history()
        assert len(history) == 1

    def test_remove_rule(self):
        rule = AlertRule(
            name="removable",
            description="Removable",
            severity=AlertSeverity.INFO,
            condition=lambda: True,
            cooldown_seconds=0,
        )
        self.manager.register_rule(rule)
        self.manager.remove_rule("removable")
        alerts = self.manager.evaluate()
        assert len(alerts) == 0

    def test_alert_to_dict(self):
        rule = AlertRule(
            name="dict_rule",
            description="Dict test",
            severity=AlertSeverity.CRITICAL,
            condition=lambda: True,
            cooldown_seconds=0,
        )
        self.manager.register_rule(rule)
        self.manager.evaluate()
        alert = self.manager.get_active_alerts()[0]
        d = alert.to_dict()
        assert d["rule_name"] == "dict_rule"
        assert d["severity"] == "critical"
        assert d["state"] == "firing"

    def test_clear(self):
        rule = AlertRule(
            name="clear_rule",
            description="Clear",
            severity=AlertSeverity.INFO,
            condition=lambda: True,
            cooldown_seconds=0,
        )
        self.manager.register_rule(rule)
        self.manager.evaluate()
        self.manager.clear()
        assert len(self.manager.get_active_alerts()) == 0
        assert len(self.manager.get_alert_history()) == 0


class TestAlertRuleFactories:
    """Tests for alert rule factory functions."""

    def test_error_rate_rule_fires(self):
        error_counter = Counter("errors")
        total_counter = Counter("total")
        total_counter.inc(100)
        error_counter.inc(20)  # 20% error rate

        rule = create_error_rate_rule(
            "high_errors", error_counter, total_counter, threshold=0.1
        )
        assert rule.condition()  # 20% > 10%

    def test_error_rate_rule_ok(self):
        error_counter = Counter("errors")
        total_counter = Counter("total")
        total_counter.inc(100)
        error_counter.inc(5)  # 5% error rate

        rule = create_error_rate_rule(
            "low_errors", error_counter, total_counter, threshold=0.1
        )
        assert not rule.condition()  # 5% < 10%

    def test_error_rate_rule_no_requests(self):
        error_counter = Counter("errors")
        total_counter = Counter("total")
        rule = create_error_rate_rule(
            "no_requests", error_counter, total_counter, threshold=0.1
        )
        assert not rule.condition()  # No requests = no alert

    def test_service_health_rule_down(self):
        health = Gauge("health")
        health.set(0)
        rule = create_service_health_rule("svc_down", health)
        assert rule.condition()

    def test_service_health_rule_up(self):
        health = Gauge("health")
        health.set(1)
        rule = create_service_health_rule("svc_up", health)
        assert not rule.condition()

    def test_compliance_violation_rule(self):
        violations = Counter("violations")
        violations.inc(5)
        rule = create_compliance_violation_rule("violations", violations, threshold=3)
        assert rule.condition()  # 5 > 3

    def test_compliance_violation_rule_ok(self):
        violations = Counter("violations")
        violations.inc(2)
        rule = create_compliance_violation_rule("violations_ok", violations, threshold=3)
        assert not rule.condition()  # 2 <= 3


# ============================================================
# Middleware Tests
# ============================================================

class TestMonitoringMiddleware:
    """Tests for MonitoringMiddleware with FastAPI."""

    @pytest.fixture
    def app_with_middleware(self):
        from fastapi import FastAPI
        from shared.monitoring.middleware import MonitoringMiddleware

        app = FastAPI()
        metrics = MetricsCollector("test_svc")
        tracer = TracingManager("test_svc")
        tracer.clear()
        metrics.reset_all()

        app.add_middleware(
            MonitoringMiddleware,
            metrics=metrics,
            tracer=tracer,
        )

        @app.get("/api/test")
        async def test_endpoint():
            return {"status": "ok"}

        @app.get("/health")
        async def health():
            return {"status": "healthy"}

        @app.get("/api/error")
        async def error_endpoint():
            from fastapi import HTTPException
            raise HTTPException(status_code=500, detail="test error")

        return app, metrics, tracer

    def test_request_metrics_collected(self, app_with_middleware):
        from starlette.testclient import TestClient
        app, metrics, tracer = app_with_middleware
        client = TestClient(app)

        response = client.get("/api/test")
        assert response.status_code == 200

        count = metrics.request_count.get(labels={
            "method": "GET", "path": "/api/test", "status_code": "200"
        })
        assert count == 1.0

    def test_request_duration_recorded(self, app_with_middleware):
        from starlette.testclient import TestClient
        app, metrics, tracer = app_with_middleware
        client = TestClient(app)

        client.get("/api/test")
        duration_count = metrics.request_duration.get_count(labels={
            "method": "GET", "path": "/api/test"
        })
        assert duration_count == 1

    def test_trace_headers_in_response(self, app_with_middleware):
        from starlette.testclient import TestClient
        app, metrics, tracer = app_with_middleware
        client = TestClient(app)

        response = client.get("/api/test")
        assert "x-trace-id" in response.headers
        assert "x-span-id" in response.headers

    def test_trace_propagation(self, app_with_middleware):
        from starlette.testclient import TestClient
        app, metrics, tracer = app_with_middleware
        client = TestClient(app)

        response = client.get("/api/test", headers={
            "X-Trace-ID": "propagated-trace-123",
            "X-Span-ID": "parent-span-456",
            "X-Service-Name": "gateway",
        })
        assert response.headers["x-trace-id"] == "propagated-trace-123"

    def test_excluded_paths_not_instrumented(self, app_with_middleware):
        from starlette.testclient import TestClient
        app, metrics, tracer = app_with_middleware
        client = TestClient(app)

        client.get("/health")
        # /health is excluded, so no metrics should be recorded for it
        count = metrics.request_count.get(labels={
            "method": "GET", "path": "/health", "status_code": "200"
        })
        assert count == 0.0

    def test_error_response_tracked(self, app_with_middleware):
        from starlette.testclient import TestClient
        app, metrics, tracer = app_with_middleware
        client = TestClient(app)

        response = client.get("/api/error")
        assert response.status_code == 500

        count = metrics.request_count.get(labels={
            "method": "GET", "path": "/api/error", "status_code": "500"
        })
        assert count == 1.0

    def test_active_requests_returns_to_zero(self, app_with_middleware):
        from starlette.testclient import TestClient
        app, metrics, tracer = app_with_middleware
        client = TestClient(app)

        client.get("/api/test")
        assert metrics.active_requests.get() == 0.0

    def test_multiple_requests_accumulate(self, app_with_middleware):
        from starlette.testclient import TestClient
        app, metrics, tracer = app_with_middleware
        client = TestClient(app)

        for _ in range(3):
            client.get("/api/test")

        count = metrics.request_count.get(labels={
            "method": "GET", "path": "/api/test", "status_code": "200"
        })
        assert count == 3.0
