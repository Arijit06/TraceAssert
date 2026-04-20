package com.traceassert;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public class TraceAssertions {

    private final Trace trace;

    public TraceAssertions(Trace trace) {
        this.trace = trace;
    }

    // ── central failure method ────────────────────────────────

    private TraceAssertions fail(String message) {
        throw new AssertionError(
            "\nTrace '" + trace.traceId.substring(0, 8) + "':\n"
            + "  " + message
        );
    }

    // ── span access ──────────────────────────────────────────

    /**
     * Find a span by name and return SpanAssertions.
     * This is the bridge between trace-level and span-level assertions.
     * Equivalent of trace_assert.span() in Python.
     */
    public SpanAssertions span(String name) {
        Span span = trace.getSpan(name);
        return new SpanAssertions(span);
    }

    // ── trace level assertions ────────────────────────────────

    /**
     * Assert the trace contains exactly N spans.
     * Equivalent of assert_span_count() in Python.
     */
    public TraceAssertions assertSpanCount(int expectedCount) {
        int actualCount = trace.spanCount();

        if (actualCount != expectedCount) {
            List<String> spanNames = new ArrayList<>();
            for (Span s : trace.spans) {
                spanNames.add(s.name);
            }

            return fail(
                "expected exactly " + expectedCount + " spans\n"
                + "  but found " + actualCount + "\n"
                + "  spans present: " + spanNames
            );
        }

        return this;
    }

    /**
     * Assert a specific service was involved in this trace.
     * Equivalent of assert_service_called() in Python.
     */
    public TraceAssertions assertServiceCalled(String serviceName) {
        List<Span> serviceSpans = trace.getSpansByService(serviceName);

        if (serviceSpans.isEmpty()) {
            Set<String> allServices = new HashSet<>();
            for (Span s : trace.spans) {
                allServices.add(s.serviceName);
            }

            return fail(
                "expected service '" + serviceName + "' to be called\n"
                + "  but it was not found in this trace\n"
                + "  services that were called: " + allServices
            );
        }

        return this;
    }

    /**
     * Assert a service was NOT involved in this trace.
     * Equivalent of assert_service_not_called() in Python.
     */
    public TraceAssertions assertServiceNotCalled(String serviceName) {
        List<Span> serviceSpans = trace.getSpansByService(serviceName);

        if (!serviceSpans.isEmpty()) {
            return fail(
                "expected service '" + serviceName + "' NOT to be called\n"
                + "  but found " + serviceSpans.size() + " span(s) from it"
            );
        }

        return this;
    }
}