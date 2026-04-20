# service-d/app.py
import json
import threading
from kafka import KafkaConsumer
from opentelemetry import trace, propagate
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource

# ── OTel setup ────────────────────────────────────────────────
provider = TracerProvider(
    resource=Resource(attributes={"service.name": "service-d"})
)
exporter = OTLPSpanExporter(endpoint="http://localhost:4317", insecure=True)
provider.add_span_processor(BatchSpanProcessor(exporter))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("service-d")


def consume_orders():
    """
    Runs in a background thread.
    Continuously reads messages from the order-placed topic.
    """
    consumer = KafkaConsumer(
        "order-placed",
        bootstrap_servers="localhost:9092",
        # Start reading from the earliest unread message
        auto_offset_reset="earliest",
        # Deserialize JSON bytes back to Python dict automatically
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        # Consumer group ID — Kafka uses this to track
        # which messages this consumer has already processed
        group_id="order-processor"
    )

    print("service-d listening for orders...")

    for message in consumer:
        # ── Extract trace context from message headers ────────

        # Step 1 — convert Kafka header format back to a dict
        # Kafka gives us [(key_str, value_bytes), ...]
        # propagate.extract() needs {key_str: value_str}
        carrier = {
            k: v.decode("utf-8")
            for k, v in message.headers
        }

        # Step 2 — extract the trace context from the carrier
        # This gives us a context object containing the
        # trace ID that service-b injected
        ctx = propagate.extract(carrier)

        # Step 3 — start a new span as a CHILD of the original
        # By passing context=ctx, this span becomes a child
        # of service-b's publish-to-kafka span
        # Same trace ID — connected waterfall in Jaeger
        with tracer.start_as_current_span(
            "consume-order",
            context=ctx
        ) as span:
            order = message.value

            span.set_attribute("messaging.system", "kafka")
            span.set_attribute("messaging.source", "order-placed")
            span.set_attribute("order.id", order.get("order_id"))
            span.set_attribute("order.item", order.get("item"))
            span.set_attribute("order.quantity", order.get("quantity"))

            # Simulate processing the order
            with tracer.start_as_current_span("process-order") as ps:
                ps.set_attribute("order.status", "processing")
                ps.set_attribute("warehouse.notified", True)

            print(f"Processed order: {order}")


if __name__ == "__main__":
    # Run the consumer in a background thread so we can
    # add other things to this service later if needed
    thread = threading.Thread(target=consume_orders, daemon=True)
    thread.start()

    # Keep the main thread alive
    print("service-d started")
    thread.join()