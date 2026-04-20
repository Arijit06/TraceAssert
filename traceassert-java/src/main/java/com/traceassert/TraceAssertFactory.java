package com.traceassert;

import com.fasterxml.jackson.databind.JsonNode;

import java.util.HashSet;
import java.util.Set;

public class TraceAssertFactory {

    private final String serviceName;
    private final JaegerClient client;
    private final Set<String> knownIds;

    public TraceAssertFactory(String serviceName) {
        this.serviceName = serviceName;
        this.client = new JaegerClient();
        this.knownIds = new HashSet<>();
    }

    /**
     * Call BEFORE firing your request.
     * Snapshots all currently known trace IDs.
     * Equivalent of factory.capture() in Python.
     */
    public TraceAssertFactory capture() {
        try {
            JsonNode traces = client.getTraces(serviceName, 20);
            if (traces != null && traces.isArray()) {
                for (JsonNode trace : traces) {
                    knownIds.add(trace.get("traceID").asText());
                }
            }
        } catch (Exception e) {
            // no traces yet — start with empty set
        }
        return this;
    }

    /**
     * Call AFTER firing your request.
     *
     * Loop 1 — finds new trace ID not in captured snapshot
     * Loop 2 — polls by ID until span count stabilises
     *           AND matches expectedSpans if provided
     *
     * Equivalent of factory.fetch() in Python.
     */
    public TraceAssertions fetch(int expectedSpans) {
        return fetch(expectedSpans, 15);
    }

    public TraceAssertions fetch(int expectedSpans, int timeoutSeconds) {
        long deadline = System.currentTimeMillis() + (timeoutSeconds * 1000L);

        // ── Loop 1: find the new trace ID ──────────────────
        String newTraceId = null;

        while (System.currentTimeMillis() < deadline) {
            sleep(900);

            try {
                JsonNode traces = client.getTraces(serviceName, 20);
                if (traces != null && traces.isArray()) {
                    for (JsonNode trace : traces) {
                        String id = trace.get("traceID").asText();
                        if (!knownIds.contains(id)) {
                            newTraceId = id;
                            break;
                        }
                    }
                }
            } catch (Exception e) {
                // Jaeger not ready yet — keep polling
            }

            if (newTraceId != null) break;
        }

        if (newTraceId == null) {
            throw new RuntimeException(
                "No new trace appeared for service '" + serviceName
                + "' within " + timeoutSeconds + "s. "
                + "Is the service running and instrumented?"
            );
        }

        // ── Loop 2: poll by ID until span count stabilises ─
        int previousSpanCount = -1;

        while (System.currentTimeMillis() < deadline) {
            sleep(900);

            try {
                JsonNode rawTrace = client.getTraceById(newTraceId);
                int currentSpanCount = rawTrace.get("spans").size();

                boolean countStable = currentSpanCount > 0
                        && currentSpanCount == previousSpanCount;

                boolean countCorrect = currentSpanCount == expectedSpans;

                if (countStable && countCorrect) {
                    return new TraceAssertions(new Trace(rawTrace));
                }

                previousSpanCount = currentSpanCount;

            } catch (Exception e) {
                // trace not fully indexed yet — keep polling
            }
        }

        throw new RuntimeException(
            "Trace '" + newTraceId + "' never stabilised within "
            + timeoutSeconds + "s. "
            + "Last span count was " + previousSpanCount + ". "
            + "Expected " + expectedSpans + "."
        );
    }

    /**
     * Sleep without checked exception boilerplate.
     * Java's Thread.sleep() forces you to handle
     * InterruptedException — this wrapper hides that noise.
     */
    private void sleep(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}