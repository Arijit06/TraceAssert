package com.traceassert;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;

import java.io.IOException;

public class JaegerClient {

    private final String baseUrl;
    private final OkHttpClient httpClient;
    private final ObjectMapper objectMapper;

    public JaegerClient() {
        this("localhost", 16686);
    }

    public JaegerClient(String host, int port) {
        this.baseUrl = "http://" + host + ":" + port;
        this.httpClient = new OkHttpClient();
        this.objectMapper = new ObjectMapper();
    }

    public JsonNode getTraces(String serviceName, int limit) {
        String url = baseUrl + "/api/traces"
                + "?service=" + serviceName
                + "&limit=" + limit;

        Request request = new Request.Builder()
                .url(url)
                .build();

        try (Response response = httpClient.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                throw new RuntimeException(
                    "Jaeger returned error: " + response.code()
                );
            }

            String body = response.body().string();
            JsonNode root = objectMapper.readTree(body);
            return root.get("data");

        } catch (IOException e) {
            throw new RuntimeException(
                "Failed to call Jaeger API: " + e.getMessage(), e
            );
        }
    }

    public JsonNode getTraceById(String traceId) {
        String url = baseUrl + "/api/traces/" + traceId;

        Request request = new Request.Builder()
                .url(url)
                .build();

        try (Response response = httpClient.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                throw new RuntimeException(
                    "Trace not found: " + traceId
                );
            }

            String body = response.body().string();
            JsonNode root = objectMapper.readTree(body);
            JsonNode data = root.get("data");

            if (data == null || data.isEmpty()) {
                throw new RuntimeException(
                    "No trace found with ID: " + traceId
                );
            }

            return data.get(0);

        } catch (IOException e) {
            throw new RuntimeException(
                "Failed to fetch trace by ID: " + e.getMessage(), e
            );
        }
    }

    public JsonNode getLatestTrace(String serviceName) {
        JsonNode traces = getTraces(serviceName, 1);

        if (traces == null || traces.isEmpty()) {
            throw new RuntimeException(
                "No traces found for service: " + serviceName
            );
        }

        return traces.get(0);
    }
}