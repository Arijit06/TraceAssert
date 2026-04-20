package com.traceassert;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.HashMap;
import java.util.Map;

public class Span {

    // The operation name — "check-inventory", "GET /order" etc
    public final String name;

    // Which service produced this span
    public final String serviceName;

    // Duration in milliseconds — already converted from microseconds
    public final double durationMs;

    // When this span started — used for chronological ordering
    public final long startTime;

    // Key-value attributes attached to this span
    // Equivalent of span.attributes in Python
    private final Map<String, Object> attributes;

    public Span(JsonNode rawSpan, String serviceName) {
        this.name = rawSpan.get("operationName").asText();
        this.serviceName = serviceName;

        // Jaeger stores duration in microseconds — convert to ms
        this.durationMs = rawSpan.get("duration").asLong() / 1000.0;

        this.startTime = rawSpan.get("startTime").asLong();

        // Build attributes map from raw tags array
        // Raw: [{"key": "order.item", "value": "widget"}, ...]
        // Clean: {"order.item": "widget", ...}
        this.attributes = new HashMap<>();
        JsonNode tags = rawSpan.get("tags");

        if (tags != null && tags.isArray()) {
            for (JsonNode tag : tags) {
                String key = tag.get("key").asText();
                JsonNode valueNode = tag.get("value");

                // preserve the correct type — string, number, boolean
                if (valueNode.isBoolean()) {
                    attributes.put(key, valueNode.asBoolean());
                } else if (valueNode.isNumber()) {
                    // check if it's a whole number or decimal
                    if (valueNode.isIntegralNumber()) {
                        attributes.put(key, valueNode.asLong());
                    } else {
                        attributes.put(key, valueNode.asDouble());
                    }
                } else {
                    attributes.put(key, valueNode.asText());
                }
            }
        }
    }

    /**
     * Get one attribute by key.
     * Returns null if attribute doesn't exist.
     * Equivalent of span.get_attribute() in Python
     */
    public Object getAttribute(String key) {
        return attributes.get(key);
    }

    /**
     * Get all attribute keys — useful for error messages.
     */
    public Iterable<String> getAttributeKeys() {
        return attributes.keySet();
    }

    @Override
    public String toString() {
        return String.format(
            "Span(%s @ %s, %.2fms)",
            name, serviceName, durationMs
        );
    }
}