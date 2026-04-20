package com.traceassert;

public class SpanAssertions {

    private final Span span;

    public SpanAssertions(Span span) {
        this.span = span;
    }

    // ── central failure method ────────────────────────────────

    /**
     * Every assertion failure goes through here.
     * Always includes span name and service in the message
     * so you know exactly which span failed without opening Jaeger.
     * Equivalent of _fail() in Python.
     */
    private SpanAssertions fail(String message) {
        throw new AssertionError(
            "\nSpan '" + span.name + "' on " + span.serviceName + ":\n"
            + "  " + message
        );
    }

    // ── assertions ───────────────────────────────────────────

    /**
     * Confirm this span exists in the trace.
     * If we got here, getSpan() already found it —
     * so this just returns self for chaining.
     * Equivalent of assert_exists() in Python.
     */
    public SpanAssertions assertExists() {
        return this;
    }

    /**
     * Assert a span attribute has a specific value.
     * Handles String, Integer, Long, Double, Boolean.
     * Equivalent of assert_attribute() in Python.
     */
    public SpanAssertions assertAttribute(String key, Object expectedValue) {
        Object actualValue = span.getAttribute(key);

        // check the attribute exists at all
        if (actualValue == null) {
            return fail(
                "expected attribute '" + key + "' to exist\n"
                + "  available attributes: " + span.getAttributeKeys()
            );
        }

        // normalise numeric types before comparing
        // Jaeger sometimes returns integers as Long even
        // if you set them as int — this handles that mismatch
        Object normalised = normalise(actualValue);
        Object normaliseExpected = normalise(expectedValue);

        if (!normalised.equals(normaliseExpected)) {
            return fail(
                "expected attribute '" + key + "' to equal "
                + expectedValue
                + "\n  but got " + actualValue
            );
        }

        return this;
    }

    /**
     * Assert the span completed within a time limit.
     * Equivalent of assert_duration_under_ms() in Python.
     */
    public SpanAssertions assertDurationUnderMs(double maxMs) {
        if (span.durationMs >= maxMs) {
            return fail(
                "expected duration under " + maxMs + "ms\n"
                + "  but took " + String.format("%.2f", span.durationMs) + "ms"
            );
        }
        return this;
    }

    /**
     * Assert the span took at least a minimum time.
     * Equivalent of assert_duration_over_ms() in Python.
     */
    public SpanAssertions assertDurationOverMs(double minMs) {
        if (span.durationMs <= minMs) {
            return fail(
                "expected duration over " + minMs + "ms\n"
                + "  but only took " + String.format("%.2f", span.durationMs) + "ms"
            );
        }
        return this;
    }

    // ── private helpers ───────────────────────────────────────

    /**
     * Normalise numeric types so comparison works correctly.
     *
     * The problem this solves:
     * You write: assertAttribute("order.quantity", 3)
     * Java sees 3 as an Integer.
     * Jaeger returns it as a Long.
     * Integer(3).equals(Long(3)) → false in Java — a mismatch.
     *
     * By converting all numbers to Double we avoid this entirely.
     * Double(3.0).equals(Double(3.0)) → true always.
     */
    private Object normalise(Object value) {
        if (value instanceof Number) {
            return ((Number) value).doubleValue();
        }
        return value;
    }
}