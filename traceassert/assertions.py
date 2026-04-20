
class SpanAssertions:
    """
    Assertions about one specific span.
    Every method returns self so assertions can be chained.
    """

    def __init__(self, span):
        # The Span object from models.py
        self._span = span

    # ── helpers ──────────────────────────────────────────────

    def _fail(self, message):
        """
        Central place to raise assertion failures.
        Always includes span name and service so you know exactly
        which span failed without opening Jaeger.
        """
        raise AssertionError(
            f"\nSpan '{self._span.name}' on {self._span.service_name}:\n"
            f"  {message}"
        )

    # ── assertions ───────────────────────────────────────────

    def assert_exists(self):
        """
        Confirm this span exists in the trace.
        Useful when you just want to verify a service was called.
        """
        # If we got here, the span was already found by get_span()
        # so it definitely exists — nothing to check
        # We still return self so it can be chained
        return self

    def assert_attribute(self, key, expected_value):
        """
        Assert that a span attribute has a specific value.
        e.g. span.assert_attribute("order.quantity", 3)
        """
        actual_value = self._span.get_attribute(key)

        # First check the attribute exists at all
        if actual_value is None:
            available = list(self._span.attributes.keys())
            self._fail(
                f"expected attribute '{key}' to exist\n"
                f"  available attributes: {available}"
            )

        # Then check it has the right value
        if actual_value != expected_value:
            self._fail(
                f"expected attribute '{key}' to equal {repr(expected_value)}\n"
                f"  but got {repr(actual_value)}"
            )

        return self

    def assert_duration_under_ms(self, max_ms):
        """
        Assert the span completed within a time limit.
        e.g. span.assert_duration_under_ms(50)
        """
        actual_ms = self._span.duration_ms

        if actual_ms >= max_ms:
            self._fail(
                f"expected duration under {max_ms}ms\n"
                f"  but took {actual_ms:.2f}ms"
            )

        return self

    def assert_duration_over_ms(self, min_ms):
        """
        Assert the span took at least a minimum time.
        Useful for verifying something like a cache miss actually
        hit the database and wasn't suspiciously instant.
        """
        actual_ms = self._span.duration_ms

        if actual_ms <= min_ms:
            self._fail(
                f"expected duration over {min_ms}ms\n"
                f"  but only took {actual_ms:.2f}ms"
            )

        return self

class TraceAssertions:
    """
    Assertions about the whole trace.
    Entry point for all TraceAssert usage in tests.
    """

    def __init__(self, trace):
        # The Trace object from models.py
        self._trace = trace

    def _fail(self, message):
        """Central failure with trace context."""
        raise AssertionError(
            f"\nTrace '{self._trace.trace_id[:8]}':\n"
            f"  {message}"
        )

    # ── span access ──────────────────────────────────────────

    def span(self, name):
        """
        Find a span by name and return a SpanAssertions object.
        This is the bridge between TraceAssertions and SpanAssertions.
        e.g. trace_assert.span("check-inventory").assert_attribute(...)
        """
        span = self._trace.get_span(name)
        return SpanAssertions(span)

    # ── trace-level assertions ────────────────────────────────

    def assert_span_count(self, expected_count):
        """
        Assert the trace contains exactly N spans.
        Catches hidden extra calls or missing service invocations.
        e.g. trace_assert.assert_span_count(7)
        """
        actual_count = self._trace.span_count()

        if actual_count != expected_count:
            span_names = [s.name for s in self._trace.spans]
            self._fail(
                f"expected exactly {expected_count} spans\n"
                f"  but found {actual_count}\n"
                f"  spans present: {span_names}"
            )

        return self

    def assert_service_called(self, service_name):
        """
        Assert that a specific service was involved in this trace.
        e.g. trace_assert.assert_service_called("service-b")
        """
        service_spans = self._trace.get_spans_by_service(service_name)

        if not service_spans:
            all_services = list({s.service_name for s in self._trace.spans})
            self._fail(
                f"expected service '{service_name}' to be called\n"
                f"  but it was not found in this trace\n"
                f"  services that were called: {all_services}"
            )

        return self

    def assert_service_not_called(self, service_name):
        """
        Assert a service was NOT involved in this trace.
        Useful for verifying isolation — e.g. a read-only
        endpoint should never touch the payment service.
        """
        service_spans = self._trace.get_spans_by_service(service_name)

        if service_spans:
            self._fail(
                f"expected service '{service_name}' NOT to be called\n"
                f"  but found {len(service_spans)} span(s) from it"
            )

        return self