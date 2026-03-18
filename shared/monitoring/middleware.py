"""FastAPI middleware for automatic metrics collection and trace propagation.

Instruments incoming HTTP requests with metrics (request count, duration,
active requests) and distributed tracing (correlation IDs, spans).
"""

import time
from typing import Optional
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from shared.monitoring.metrics import MetricsCollector
from shared.monitoring.tracing import TracingManager, SpanStatus, set_correlation_id


class MonitoringMiddleware(BaseHTTPMiddleware):
    """Middleware that instruments requests with metrics and tracing.

    Automatically:
    - Tracks request count, duration, and active requests
    - Propagates or creates correlation IDs
    - Creates trace spans for each request
    - Adds trace headers to responses
    """

    def __init__(
        self,
        app,
        metrics: MetricsCollector,
        tracer: TracingManager,
        excluded_paths: Optional[set] = None,
    ):
        super().__init__(app)
        self.metrics = metrics
        self.tracer = tracer
        self.excluded_paths = excluded_paths or {"/health", "/metrics"}

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path

        # Skip instrumentation for excluded paths
        if path in self.excluded_paths:
            return await call_next(request)

        method = request.method

        # Extract or create trace context
        trace_ctx = TracingManager.extract_headers(dict(request.headers))
        trace_id = trace_ctx.get("trace_id") or str(uuid4())
        parent_span_id = trace_ctx.get("parent_span_id")

        # Set correlation ID in context
        set_correlation_id(trace_id)

        # Start trace span
        span = self.tracer.start_trace(f"{method} {path}", trace_id=trace_id)
        if parent_span_id:
            span.parent_span_id = parent_span_id
        span.set_attribute("http.method", method)
        span.set_attribute("http.url", str(request.url))
        span.set_attribute("http.path", path)
        source_service = trace_ctx.get("source_service")
        if source_service:
            span.set_attribute("source_service", source_service)

        # Track active requests
        self.metrics.active_requests.inc()
        start_time = time.time()

        try:
            response = await call_next(request)
            status_code = str(response.status_code)

            span.set_attribute("http.status_code", response.status_code)
            if response.status_code >= 400:
                span.set_status(SpanStatus.ERROR, f"HTTP {response.status_code}")
            else:
                span.set_status(SpanStatus.OK)

        except Exception as exc:
            status_code = "500"
            span.set_status(SpanStatus.ERROR, str(exc))
            span.add_event("exception", {"type": type(exc).__name__, "message": str(exc)})
            raise
        finally:
            duration = time.time() - start_time

            # Record metrics
            self.metrics.request_count.inc(labels={
                "method": method,
                "path": path,
                "status_code": status_code,
            })
            self.metrics.request_duration.observe(duration, labels={
                "method": method,
                "path": path,
            })
            self.metrics.active_requests.dec()

            # End span
            span.set_attribute("http.duration_ms", duration * 1000)
            self.tracer.end_span(span)

        # Add trace headers to response
        response.headers["X-Trace-ID"] = trace_id
        response.headers["X-Span-ID"] = span.span_id

        return response
