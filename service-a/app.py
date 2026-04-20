# service-a/app.py
import requests
from flask import Flask, jsonify
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.sdk.resources import Resource

# --- Set up OpenTelemetry ---


provider = TracerProvider(
    resource=Resource(attributes={"service.name": "service-a"})
)
exporter = OTLPSpanExporter(endpoint="http://localhost:4317", insecure=True)
provider.add_span_processor(BatchSpanProcessor(exporter))
trace.set_tracer_provider(provider)

tracer = trace.get_tracer("service-a")

app = Flask(__name__)
FlaskInstrumentor().instrument_app(app)   # auto-creates spans for every request
RequestsInstrumentor().instrument()        # auto-creates spans for outgoing HTTP calls

@app.route("/order")
def order():
    # This call to service-b will automatically carry the trace ID in headers
    response = requests.get("http://localhost:5001/process")
    return jsonify({"service": "A", "downstream": response.json()})

if __name__ == "__main__":
    app.run(port=5000)