"""Prometheus-compatible metrics collection with in-memory storage.

Provides Counter, Histogram, and Gauge metric types that can be
exported in Prometheus exposition format. Uses in-memory storage
for testing; production would use a real Prometheus client.
"""

import time
import threading
import math
from typing import Dict, List, Optional, Tuple


class Counter:
    """A monotonically increasing counter metric."""

    def __init__(self, name: str, description: str = "", labels: Optional[List[str]] = None):
        self.name = name
        self.description = description
        self.label_names = labels or []
        self._values: Dict[Tuple[str, ...], float] = {}
        self._lock = threading.Lock()

    def inc(self, value: float = 1.0, labels: Optional[Dict[str, str]] = None) -> None:
        """Increment the counter."""
        if value < 0:
            raise ValueError("Counter can only be incremented by non-negative values")
        key = self._label_key(labels)
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) + value

    def get(self, labels: Optional[Dict[str, str]] = None) -> float:
        """Get current counter value."""
        key = self._label_key(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def _label_key(self, labels: Optional[Dict[str, str]] = None) -> Tuple[str, ...]:
        if not labels:
            return ()
        return tuple(labels.get(k, "") for k in self.label_names)

    def reset(self) -> None:
        """Reset all values (for testing)."""
        with self._lock:
            self._values.clear()


class Histogram:
    """A histogram metric for tracking value distributions."""

    DEFAULT_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, float("inf"))

    def __init__(self, name: str, description: str = "",
                 labels: Optional[List[str]] = None,
                 buckets: Optional[Tuple[float, ...]] = None):
        self.name = name
        self.description = description
        self.label_names = labels or []
        self.buckets = buckets or self.DEFAULT_BUCKETS
        self._counts: Dict[Tuple[str, ...], Dict[float, int]] = {}
        self._sums: Dict[Tuple[str, ...], float] = {}
        self._totals: Dict[Tuple[str, ...], int] = {}
        self._lock = threading.Lock()

    def observe(self, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        """Record an observation."""
        key = self._label_key(labels)
        with self._lock:
            if key not in self._counts:
                self._counts[key] = {b: 0 for b in self.buckets}
                self._sums[key] = 0.0
                self._totals[key] = 0
            for bucket in self.buckets:
                if value <= bucket:
                    self._counts[key][bucket] += 1
            self._sums[key] += value
            self._totals[key] += 1

    def get_count(self, labels: Optional[Dict[str, str]] = None) -> int:
        """Get total observation count."""
        key = self._label_key(labels)
        with self._lock:
            return self._totals.get(key, 0)

    def get_sum(self, labels: Optional[Dict[str, str]] = None) -> float:
        """Get sum of all observations."""
        key = self._label_key(labels)
        with self._lock:
            return self._sums.get(key, 0.0)

    def get_average(self, labels: Optional[Dict[str, str]] = None) -> float:
        """Get average of observations."""
        key = self._label_key(labels)
        with self._lock:
            total = self._totals.get(key, 0)
            if total == 0:
                return 0.0
            return self._sums.get(key, 0.0) / total

    def _label_key(self, labels: Optional[Dict[str, str]] = None) -> Tuple[str, ...]:
        if not labels:
            return ()
        return tuple(labels.get(k, "") for k in self.label_names)

    def reset(self) -> None:
        """Reset all values (for testing)."""
        with self._lock:
            self._counts.clear()
            self._sums.clear()
            self._totals.clear()


class Gauge:
    """A gauge metric that can go up and down."""

    def __init__(self, name: str, description: str = "", labels: Optional[List[str]] = None):
        self.name = name
        self.description = description
        self.label_names = labels or []
        self._values: Dict[Tuple[str, ...], float] = {}
        self._lock = threading.Lock()

    def set(self, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        """Set the gauge to a specific value."""
        key = self._label_key(labels)
        with self._lock:
            self._values[key] = value

    def inc(self, value: float = 1.0, labels: Optional[Dict[str, str]] = None) -> None:
        """Increment the gauge."""
        key = self._label_key(labels)
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) + value

    def dec(self, value: float = 1.0, labels: Optional[Dict[str, str]] = None) -> None:
        """Decrement the gauge."""
        key = self._label_key(labels)
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) - value

    def get(self, labels: Optional[Dict[str, str]] = None) -> float:
        """Get current gauge value."""
        key = self._label_key(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def _label_key(self, labels: Optional[Dict[str, str]] = None) -> Tuple[str, ...]:
        if not labels:
            return ()
        return tuple(labels.get(k, "") for k in self.label_names)

    def reset(self) -> None:
        """Reset all values (for testing)."""
        with self._lock:
            self._values.clear()


class MetricsCollector:
    """Central metrics registry and collector.

    Manages all metrics for a service and provides Prometheus-compatible export.
    """

    def __init__(self, service_name: str):
        self.service_name = service_name
        self._counters: Dict[str, Counter] = {}
        self._histograms: Dict[str, Histogram] = {}
        self._gauges: Dict[str, Gauge] = {}

        # Pre-register common metrics
        self.request_count = self.counter(
            "http_requests_total",
            "Total HTTP requests",
            labels=["method", "path", "status_code"],
        )
        self.request_duration = self.histogram(
            "http_request_duration_seconds",
            "HTTP request duration in seconds",
            labels=["method", "path"],
        )
        self.active_requests = self.gauge(
            "http_active_requests",
            "Currently active HTTP requests",
        )

    def counter(self, name: str, description: str = "",
                labels: Optional[List[str]] = None) -> Counter:
        """Register and return a counter metric."""
        full_name = f"{self.service_name}_{name}"
        if full_name not in self._counters:
            self._counters[full_name] = Counter(full_name, description, labels)
        return self._counters[full_name]

    def histogram(self, name: str, description: str = "",
                  labels: Optional[List[str]] = None,
                  buckets: Optional[Tuple[float, ...]] = None) -> Histogram:
        """Register and return a histogram metric."""
        full_name = f"{self.service_name}_{name}"
        if full_name not in self._histograms:
            self._histograms[full_name] = Histogram(full_name, description, labels, buckets)
        return self._histograms[full_name]

    def gauge(self, name: str, description: str = "",
              labels: Optional[List[str]] = None) -> Gauge:
        """Register and return a gauge metric."""
        full_name = f"{self.service_name}_{name}"
        if full_name not in self._gauges:
            self._gauges[full_name] = Gauge(full_name, description, labels)
        return self._gauges[full_name]

    def export_metrics(self) -> str:
        """Export all metrics in Prometheus exposition format."""
        lines: List[str] = []

        for name, counter in self._counters.items():
            lines.append(f"# HELP {name} {counter.description}")
            lines.append(f"# TYPE {name} counter")
            for label_key, value in counter._values.items():
                label_str = self._format_labels(counter.label_names, label_key)
                lines.append(f"{name}{label_str} {value}")

        for name, histogram in self._histograms.items():
            lines.append(f"# HELP {name} {histogram.description}")
            lines.append(f"# TYPE {name} histogram")
            for label_key in histogram._totals:
                label_str = self._format_labels(histogram.label_names, label_key)
                lines.append(f"{name}_count{label_str} {histogram._totals[label_key]}")
                lines.append(f"{name}_sum{label_str} {histogram._sums[label_key]}")

        for name, gauge in self._gauges.items():
            lines.append(f"# HELP {name} {gauge.description}")
            lines.append(f"# TYPE {name} gauge")
            for label_key, value in gauge._values.items():
                label_str = self._format_labels(gauge.label_names, label_key)
                lines.append(f"{name}{label_str} {value}")

        return "\n".join(lines)

    @staticmethod
    def _format_labels(label_names: List[str], label_key: Tuple[str, ...]) -> str:
        """Format labels for Prometheus exposition."""
        if not label_names or not label_key:
            return ""
        pairs = [f'{n}="{v}"' for n, v in zip(label_names, label_key)]
        return "{" + ",".join(pairs) + "}"

    def reset_all(self) -> None:
        """Reset all metrics (for testing)."""
        for c in self._counters.values():
            c.reset()
        for h in self._histograms.values():
            h.reset()
        for g in self._gauges.values():
            g.reset()
