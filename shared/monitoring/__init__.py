"""Monitoring and observability module.

Provides metrics collection, distributed tracing, alerting,
and FastAPI middleware for automatic instrumentation.
"""

from shared.monitoring.metrics import MetricsCollector, Counter, Histogram, Gauge
from shared.monitoring.tracing import TracingManager, Span
from shared.monitoring.alerts import AlertManager, AlertRule, AlertSeverity

__all__ = [
    "MetricsCollector",
    "Counter",
    "Histogram",
    "Gauge",
    "TracingManager",
    "Span",
    "AlertManager",
    "AlertRule",
    "AlertSeverity",
]
