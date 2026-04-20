
class Span:
    """
    Wraps one raw span dict from Jaeger.
    Gives clean properties instead of raw JSON access.
    """

    def __init__(self, raw_span, service_name):
        # Store the raw dict in case we ever need it
        self._raw = raw_span

        # The name of the operation — "check-inventory", "GET /order" etc.
        self.name = raw_span["operationName"]

        # service_name is passed in from outside because it lives
        # in the "processes" dict on the Trace, not on the span itself
        self.service_name = service_name

        # Jaeger stores duration in MICROSECONDS
        # We convert to milliseconds here so assertions read naturally
        # e.g. assert_duration_under_ms(50) not assert_duration_under_us(50000)
        self.duration_ms = raw_span["duration"] / 1000

        # Start time in microseconds since epoch — used for ordering spans
        self.start_time = raw_span["startTime"]

        # Build a clean dictionary from the raw tags list
        # Raw format:  [{"key": "order.item", "value": "widget"}, ...]
        # Clean format: {"order.item": "widget", ...}
        self.attributes = {
            tag["key"]: tag["value"]
            for tag in raw_span.get("tags", [])
        }

    def get_attribute(self, key):
        """
        Get one attribute by key.
        Returns None if the attribute doesn't exist.
        """
        return self.attributes.get(key)

    def __repr__(self):
        """
        Makes the span print nicely when debugging.
        e.g. Span(check-inventory @ service-b, 19.65ms)
        """
        return (
            f"Span({self.name} @ {self.service_name}, "
            f"{self.duration_ms:.2f}ms)"
        )



class Trace:
    """
    Wraps one full trace from Jaeger.
    Contains all Span objects and lets you find them by name.
    """

    def __init__(self, raw_trace):
        self._raw = raw_trace
        self.trace_id = raw_trace["traceID"]

        # Build the process ID → service name lookup table
        # raw_trace["processes"] looks like:
        # {"p1": {"serviceName": "service-b"}, "p6": {"serviceName": "service-a"}}
        self._process_map = {
            process_id: info["serviceName"]
            for process_id, info in raw_trace["processes"].items()
        }

        # Build Span objects for every span in the trace
        # We pass the service name in by looking up the span's processID
        self.spans = [
            Span(
                raw_span=raw_span,
                service_name=self._process_map.get(raw_span["processID"], "unknown")
            )
            for raw_span in raw_trace["spans"]
        ]

        # Sort spans by start time so they're in chronological order
        self.spans.sort(key=lambda s: s.start_time)

    def get_span(self, name):
        """
        Find a span by its operation name.
        e.g. trace.get_span("check-inventory")
        Returns the first match — raises an error if not found.
        """
        for span in self.spans:
            if span.name == name:
                return span

        # If we get here, no span had that name
        # Give a helpful error showing what spans DO exist
        available = [s.name for s in self.spans]
        raise ValueError(
            f"No span named '{name}' found in this trace.\n"
            f"Available spans: {available}"
        )

    def get_spans_by_service(self, service_name):
        """
        Get all spans that belong to a specific service.
        e.g. trace.get_spans_by_service("service-b") → 3 spans
        """
        return [
            span for span in self.spans
            if span.service_name == service_name
        ]

    def span_count(self):
        """Total number of spans in this trace."""
        return len(self.spans)

    def __repr__(self):
        return (
            f"Trace(id={self.trace_id[:8]}..., "
            f"{self.span_count()} spans)"
        )