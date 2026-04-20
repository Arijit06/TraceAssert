# TraceAssert

> Observability-driven test assertions for distributed systems.

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue)](https://python.org)
[![pytest](https://img.shields.io/badge/pytest-plugin-green)](https://pytest.org)
[![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-SDK-blueviolet)](https://opentelemetry.io)
[![LangGraph](https://img.shields.io/badge/LangGraph-agent-yellow)](https://langchain-ai.github.io/langgraph)

---

## The Problem

Most teams test distributed systems like this:

```python
def test_checkout():
    response = requests.post("/checkout", json={"item": "widget"})
    assert response.status_code == 200  # ← this is all you know
```

That test passes even if:
- The fraud check was silently skipped
- The database query took 8 seconds
- The Kafka message was never published
- The payment service was called 3 times due to a retry bug

**The response code tells you the door opened. It tells you nothing about every room the request walked through.**

---

## The Solution

TraceAssert bridges the gap between observability and testing. It lets you assert on the full distributed journey — not just the HTTP response.

```python
def test_checkout_flow(trace_assert):
    factory = trace_assert("service-a")
    factory.capture()

    response = requests.post("/checkout")
    assert response.status_code == 200

    ta = factory.fetch(expected_spans=10)

    # assert on the full journey
    ta.assert_span_count(10)
    ta.assert_service_called("fraud-service")
    ta.assert_service_called("payment-service")

    # assert on internal business logic
    ta.span("fraud-check") \
      .assert_exists() \
      .assert_duration_under_ms(100)

    # assert on async Kafka messages
    ta.span("publish-to-kafka") \
      .assert_attribute("messaging.destination", "order-placed") \
      .assert_attribute("order.item", "widget")

    # assert the consumer processed it
    ta.span("consume-order") \
      .assert_attribute("order.id", "42")
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Your Services                            │
│  service-a ──HTTP──► service-b ──HTTP──► service-c         │
│                          │                                  │
│                        Kafka                                │
│                          │                                  │
│                      service-d (consumer)                   │
└──────────────┬──────────────────────────────────────────────┘
               │ OpenTelemetry SDK (spans via OTLP/gRPC)
               ▼
┌─────────────────────────────────────────────────────────────┐
│                      Jaeger                                 │
│         Stores spans. Groups by trace ID.                   │
│         HTTP API on port 16686.                             │
└──────────────┬──────────────────────────────────────────────┘
               │ HTTP API
               ▼
┌─────────────────────────────────────────────────────────────┐
│                   TraceAssert Library                       │
│                                                             │
│  JaegerClient ──► Trace + Span ──► Assertions ──► Plugin   │
│                                                             │
│  Stabilisation polling: finds new trace ID, polls until     │
│  span count stable across two consecutive fetches.          │
└──────────────┬──────────────────────────────────────────────┘
               │
          pytest plugin
```

---

## Features

### Trace-level assertions

```python
ta.assert_span_count(10)                    # exactly 10 spans
ta.assert_service_called("service-b")       # service was involved
ta.assert_service_not_called("service-x")   # service was NOT involved
```

### Span-level assertions

```python
ta.span("check-inventory") \
  .assert_exists() \
  .assert_attribute("order.item", "widget") \
  .assert_attribute("order.quantity", 3) \
  .assert_duration_under_ms(100)
```

### Kafka / async assertions

```python
ta.span("publish-to-kafka") \
  .assert_attribute("messaging.system", "kafka") \
  .assert_attribute("messaging.destination", "order-placed")

ta.span("consume-order") \
  .assert_attribute("order.id", "42")
```

### LangGraph agent — auto-generate tests from production traces

```bash
python3 agent/run.py --service service-a --traces 5
```

The agent reads real production traces, identifies consistent patterns, and generates
a complete pytest test file automatically — with safe duration limits calculated from
real observed data.

---

## How It Works

### The stabilisation polling problem

Jaeger stores spans as they arrive. Services flush spans asynchronously via
`BatchSpanProcessor` every ~500ms. Fetching a trace immediately after an HTTP response
gives you a partial trace.

TraceAssert solves this with two-loop stabilisation polling:

```
Loop 1: poll Jaeger search every 900ms until a new trace ID appears
        (900ms > 500ms flush interval — prevents false stable readings)

Loop 2: poll that specific trace ID every 900ms
        until span count is stable across two consecutive fetches
        AND equals the expected span count

Result: guaranteed complete trace, no fixed waits, CI safe
```

### Kafka trace context propagation

Kafka breaks distributed traces because there are no HTTP headers to carry the trace ID.
TraceAssert solves this using the W3C traceparent standard:

```python
# Producer (service-b)
carrier = {}
propagate.inject(carrier)
headers = [(k, v.encode("utf-8")) for k, v in carrier.items()]
producer.send("order-placed", value=payload, headers=headers)

# Consumer (service-d)
carrier = {k: v.decode("utf-8") for k, v in message.headers}
ctx = propagate.extract(carrier)
with tracer.start_as_current_span("consume-order", context=ctx):
    # child of the producer span — same trace ID — connected waterfall
    pass
```

### LangGraph agent pipeline

```
Node 1: fetch_traces
  → calls JaegerClient
  → calculates safe duration limits (max observed × 5, floor 10ms)
  → filters noise attributes (http.*, net.*, internal.*)
  → writes clean TraceData to state

Node 2: analyse_patterns
  → sends formatted trace data to Llama 3.3 70B via Groq
  → LLM identifies consistent patterns across all traces
  → writes analysis to state

Node 3: generate_tests
  → sends analysis + TraceAssert API example to LLM
  → LLM writes complete pytest file
  → strips markdown fences and inline comments
  → saves to tests/test_generated_{service}.py
```

---

## Project Structure

```
traceassert-demo/
├── service-a/app.py          # Flask frontend API
├── service-b/app.py          # Orders service + Kafka producer
├── service-c/app.py          # Inventory service
├── service-d/app.py          # Kafka consumer
├── docker-compose.yml        # Jaeger + Kafka (KRaft mode)
│
├── traceassert/              # Python library
│   ├── jaeger_client.py      # Jaeger HTTP API client
│   ├── models.py             # Trace and Span objects
│   ├── assertions.py         # TraceAssertions + SpanAssertions
│   └── plugin.py             # pytest fixture + stabilisation polling
│
├── tests/
│   ├── conftest.py           # registers pytest fixture
│   ├── test_order.py         # hand-written trace assertions
│   └── test_generated_*.py  # agent-generated tests
│
└── agent/                    # LangGraph agent
    ├── state.py              # AgentState TypedDict
    ├── nodes.py              # fetch_traces, analyse_patterns, generate_tests
    ├── graph.py              # wires nodes into StateGraph
    └── run.py                # CLI entry point
```

---

## Quick Start

### Prerequisites

- Python 3.9+
- Docker Desktop

### 1. Clone and install

```bash
git clone https://github.com/Arijit06/TraceAssert.git
cd traceassert-demo
python3 -m venv venv && source venv/bin/activate
pip install flask opentelemetry-sdk opentelemetry-instrumentation-flask \
    opentelemetry-instrumentation-requests \
    opentelemetry-exporter-otlp-proto-grpc requests kafka-python \
    langgraph langchain-groq langchain-core python-dotenv pytest
```

### 2. Start infrastructure

```bash
docker compose up -d
```

### 3. Start services

```bash
# four separate terminal tabs
python3 service-a/app.py
python3 service-b/app.py
python3 service-c/app.py
python3 service-d/app.py
```

### 4. Fire a request

```bash
curl http://localhost:5000/order
```

Open `http://localhost:16686` — you should see a trace with 10 spans across 4 services
including the async Kafka consumer span connected to the same waterfall.

### 5. Run hand-written tests

```bash
pytest tests/test_order.py -v
```

### 6. Generate tests from production traces

```bash
# add your Groq API key
echo "GROQ_API_KEY=gsk_..." > .env

# generate tests from 5 recent traces
python3 agent/run.py --service service-a --traces 5

# run the generated tests
pytest tests/test_generated_service_a.py -v
```



## The Hard Problems Solved

**1. Trace completeness detection**

Jaeger has no concept of a complete trace. Spans arrive from multiple services on
independent 500ms flush cycles. TraceAssert uses stabilisation polling — poll at
900ms intervals until span count is stable AND matches expected. Works reliably in
CI without hardcoded waits.

**2. Kafka async trace propagation**

Kafka breaks the trace chain because there are no HTTP headers. TraceAssert propagates
W3C traceparent through Kafka message headers manually — connecting producer and
consumer spans into one waterfall across the async boundary.

**3. Safe duration limits in generated tests**

LLMs set duration limits at 2x the observed average — too tight for CI machines.
The agent calculates `max(max_observed × 5, 10ms)` — giving 5x headroom over the
worst observed case with a 10ms floor.

---

## Tech Stack

| Component | Technology |
|---|---|
| Distributed tracing | OpenTelemetry SDK |
| Trace backend | Jaeger |
| Async messaging | Apache Kafka (KRaft mode, no Zookeeper) |
| Test framework | pytest |
| AI agent framework | LangGraph |
| LLM | Llama 3.3 70B via Groq |
| Infrastructure | Docker Compose |


## Author

Arijit
