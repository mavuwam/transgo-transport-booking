"""Distributed tracing with OpenTelemetry-compatible interface.

Provides correlation ID propagation, span tracking, and
cross-service request flow tracing. Uses in-memory storage
for testing; production would use Jaeger/Zipkin exporters.
"""

import time
import threading
import contextvars
from typing import Any, Dict, List, Optional
from uuid import uuid4
from enum import Enum


# Context variable for current trace/span propagation
_current_trace_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "_current_trace_id", default=None
)
_current_span_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "_current_span_id", default=None
)


class SpanStatus(str, Enum):
    """Status of a tracing span."""
    OK = "ok"
    ERROR = "error"
    UNSET = "unset"


class Span:
    """A single unit of work in a distributed trace."""

    def __init__(
        self,
        name: str,
        trace_id: str,
        span_id: Optional[str] = None,
        parent_span_id: Optional[str] = None,
        service_name: str = "",
    ):
        self.name = name
        self.trace_id = trace_id
        self.span_id = span_id or str(uuid4())[:16]
        self.parent_span_id = parent_span_id
        self.service_name = service_name
        self.start_time = time.time()
        self.end_time: Optional[float] = None
        self.status = SpanStatus.UNSET
        self.attributes: Dict[str, Any] = {}
        self.events: List[Dict[str, Any]] = []

    def set_attribute(self, key: str, value: Any) -> "Span":
        """Set a span attribute."""
        self.attributes[key] = value
        return self

    def add_event(self, name: str, attributes: Optional[Dict[str, Any]] = None) -> "Span":
        """Add an event to the span."""
        self.events.append({
            "name": name,
            "timestamp": time.time(),
            "attributes": attributes or {},
        })
        return self

    def set_status(self, status: SpanStatus, description: str = "") -> "Span":
        """Set the span status."""
        self.status = status
        if description:
            self.attributes["status_description"] = description
        return self

    def end(self) -> "Span":
        """End the span and record its duration."""
        self.end_time = time.time()
        if self.status == SpanStatus.UNSET:
            self.status = SpanStatus.OK
        return self

    @property
    def duration_ms(self) -> float:
        """Duration in milliseconds."""
        end = self.end_time or time.time()
        return (end - self.start_time) * 1000

    def to_dict(self) -> Dict[str, Any]:
        """Export span as dictionary (for JSON serialization)."""
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "service_name": self.service_name,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration_ms": self.duration_ms,
            "status": self.status.value,
            "attributes": self.attributes,
            "events": self.events,
        }


class TracingManager:
    """Manages distributed traces across services.

    Provides trace creation, span management, and context propagation.
    Stores completed traces in-memory for testing; production would
    export to Jaeger/Zipkin via OpenTelemetry exporters.
    """

    def __init__(self, service_name: str, max_traces: int = 1000):
        self.service_name = service_name
        self.max_traces = max_traces
        self._traces: Dict[str, List[Span]] = {}
        self._lock = threading.Lock()

    def start_trace(self, name: str, trace_id: Optional[str] = None) -> Span:
        """Start a new trace or continue an existing one.

        Args:
            name: Name of the root span.
            trace_id: Existing trace ID for cross-service propagation.
                     Generates a new one if not provided.
        """
        tid = trace_id or str(uuid4())
        span = Span(
            name=name,
            trace_id=tid,
            service_name=self.service_name,
        )
        _current_trace_id.set(tid)
        _current_span_id.set(span.span_id)
        self._store_span(span)
        return span

    def start_span(self, name: str, parent_span: Optional[Span] = None) -> Span:
        """Start a child span within the current trace.

        Args:
            name: Name of the span.
            parent_span: Explicit parent span. Uses current context if not provided.
        """
        trace_id = _current_trace_id.get()
        parent_id = parent_span.span_id if parent_span else _current_span_id.get()

        if not trace_id:
            # No active trace, start a new one
            return self.start_trace(name)

        span = Span(
            name=name,
            trace_id=trace_id,
            parent_span_id=parent_id,
            service_name=self.service_name,
        )
        _current_span_id.set(span.span_id)
        self._store_span(span)
        return span

    def end_span(self, span: Span) -> None:
        """End a span and restore parent context."""
        span.end()
        # Restore parent span as current
        if span.parent_span_id:
            _current_span_id.set(span.parent_span_id)

    def get_current_trace_id(self) -> Optional[str]:
        """Get the current trace ID from context."""
        return _current_trace_id.get()

    def get_current_span_id(self) -> Optional[str]:
        """Get the current span ID from context."""
        return _current_span_id.get()

    def get_trace(self, trace_id: str) -> List[Span]:
        """Get all spans for a trace."""
        with self._lock:
            return list(self._traces.get(trace_id, []))

    def get_trace_count(self) -> int:
        """Get the number of stored traces."""
        with self._lock:
            return len(self._traces)

    def inject_headers(self) -> Dict[str, str]:
        """Create trace propagation headers for cross-service calls."""
        trace_id = _current_trace_id.get()
        span_id = _current_span_id.get()
        headers: Dict[str, str] = {}
        if trace_id:
            headers["X-Trace-ID"] = trace_id
        if span_id:
            headers["X-Span-ID"] = span_id
        headers["X-Service-Name"] = self.service_name
        return headers

    @staticmethod
    def extract_headers(headers: Dict[str, str]) -> Dict[str, Optional[str]]:
        """Extract trace context from incoming request headers."""
        return {
            "trace_id": headers.get("X-Trace-ID") or headers.get("x-trace-id"),
            "parent_span_id": headers.get("X-Span-ID") or headers.get("x-span-id"),
            "source_service": headers.get("X-Service-Name") or headers.get("x-service-name"),
        }

    def _store_span(self, span: Span) -> None:
        """Store a span, evicting old traces if at capacity."""
        with self._lock:
            if span.trace_id not in self._traces:
                # Evict oldest trace if at capacity
                if len(self._traces) >= self.max_traces:
                    oldest_key = next(iter(self._traces))
                    del self._traces[oldest_key]
                self._traces[span.trace_id] = []
            self._traces[span.trace_id].append(span)

    def clear(self) -> None:
        """Clear all stored traces (for testing)."""
        with self._lock:
            self._traces.clear()
        _current_trace_id.set(None)
        _current_span_id.set(None)


def get_correlation_id() -> Optional[str]:
    """Get the current correlation/trace ID from context."""
    return _current_trace_id.get()


def set_correlation_id(correlation_id: str) -> None:
    """Set the correlation/trace ID in context."""
    _current_trace_id.set(correlation_id)
