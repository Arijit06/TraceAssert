# service-b/app.py
import json
import requests
from flask import Flask, jsonify
from kafka import KafkaProducer
from opentelemetry import trace, propagate
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.sdk.resources import Resource

# ── OTel setup ────────────────────────────────────────────────
provider = TracerProvider(
    resource=Resource(attributes={"service.name": "service-b"})
)
exporter = OTLPSpanExporter(endpoint="http://localhost:4317", insecure=True)
provider.add_span_processor(BatchSpanProcessor(exporter))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("service-b")

# ── Flask setup ───────────────────────────────────────────────
app = Flask(__name__)
FlaskInstrumentor().instrument_app(app)
RequestsInstrumentor().instrument()

# ── Kafka producer setup ──────────────────────────────────────
# value_serializer converts our Python dict to JSON bytes
# automatically before sending to Kafka
producer = KafkaProducer(
    bootstrap_servers="localhost:9092",
    value_serializer=lambda v: json.dumps(v).encode("utf-8")
)


@app.route("/process")
def process():
    with tracer.start_as_current_span("check-inventory") as span:
        span.set_attribute("order.item", "widget")
        span.set_attribute("order.quantity", 3)

        response = requests.get("http://localhost:5002/check")
        available = response.json()["available"]
        span.set_attribute("inventory.available", available)

    # ── Publish to Kafka ──────────────────────────────────────
    # This is the new block — everything below is Phase 3

    with tracer.start_as_current_span("publish-to-kafka") as span:
        span.set_attribute("messaging.system", "kafka")
        span.set_attribute("messaging.destination", "order-placed")
        span.set_attribute("messaging.destination_kind", "topic")
        span.set_attribute("order.item", "widget")
        span.set_attribute("order.quantity", 3)

        # Step 1 — build a carrier dict to hold trace context
        # This starts empty — inject() will fill it
        carrier = {}

        # Step 2 — inject current trace context into the carrier
        # After this line carrier looks like:
        # {"traceparent": "00-abc123...-def456...-01"}
        propagate.inject(carrier)

        # Step 3 — convert carrier dict to Kafka header format
        # Kafka headers must be a list of (key, bytes) tuples
        headers = [
            (k, v.encode("utf-8"))
            for k, v in carrier.items()
        ]

        # Step 4 — send the message with headers attached
        message_payload = {
            "order_id": 42,
            "item": "widget",
            "quantity": 3,
            "status": "confirmed"
        }

        producer.send(
            "order-placed",
            value=message_payload,
            headers=headers
        )

        # Flush immediately so message arrives in Kafka
        # before our test tries to assert on it
        producer.flush()

        span.set_attribute("messaging.message_id", 42)

    return jsonify({
        "service": "B",
        "inventory": response.json(),
        "kafka_published": True
    })


if __name__ == "__main__":
    app.run(port=5001)