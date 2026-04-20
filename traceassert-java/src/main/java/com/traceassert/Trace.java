package com.traceassert;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class Trace {

    public final String traceId;

    // All spans in chronological order
    public final List<Span> spans;

    public Trace(JsonNode rawTrace) {
        this.traceId = rawTrace.get("traceID").asText();

        // Build process ID → service name lookup map
        // Jaeger stores: {"p1": {"serviceName": "service-b"}, ...}
        Map<String, String> processMap = new HashMap<>();
        JsonNode processes = rawTrace.get("processes");

        if (processes != null) {
            processes.fields().forEachRemaining(entry -> {
                String processId = entry.getKey();
                String serviceName = entry.getValue()
                        .get("serviceName").asText();
                processMap.put(processId, serviceName);
            });
        }

        // Build Span objects for every raw span
        this.spans = new ArrayList<>();
        JsonNode rawSpans = rawTrace.get("spans");

        if (rawSpans != null && rawSpans.isArray()) {
            for (JsonNode rawSpan : rawSpans) {
                String processId = rawSpan.get("processID").asText();
                String serviceName = processMap.getOrDefault(
                    processId, "unknown"
                );
                spans.add(new Span(rawSpan, serviceName));
            }
        }

        // Sort chronologically by start time
        // Equivalent of spans.sort(key=lambda s: s.start_time)
        spans.sort((a, b) -> Long.compare(a.startTime, b.startTime));
    }

    /**
     * Find a span by operation name.
     * Equivalent of trace.get_span() in Python.
     */
    public Span getSpan(String name) {
        for (Span span : spans) {
            if (span.name.equals(name)) {
                return span;
            }
        }

        // Build helpful error message showing available spans
        List<String> available = new ArrayList<>();
        for (Span span : spans) {
            available.add(span.name);
        }

        throw new RuntimeException(
            "No span named '" + name + "' found in trace.\n"
            + "Available spans: " + available
        );
    }

    /**
     * Get all spans from a specific service.
     * Equivalent of trace.get_spans_by_service() in Python.
     */
    public List<Span> getSpansByService(String serviceName) {
        List<Span> result = new ArrayList<>();
        for (Span span : spans) {
            if (span.serviceName.equals(serviceName)) {
                result.add(span);
            }
        }
        return result;
    }

    /**
     * Total number of spans.
     */
    public int spanCount() {
        return spans.size();
    }

    @Override
    public String toString() {
        return String.format(
            "Trace(id=%s..., %d spans)",
            traceId.substring(0, 8), spanCount()
        );
    }
}