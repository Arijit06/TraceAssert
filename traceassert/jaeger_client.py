# traceassert/jaeger_client.py
import requests


class JaegerClient:
   

    def __init__(self, host="localhost", port=16686):
        # Build the base URL from host and port
        # Default points to our local Docker Jaeger
        self.base_url = f"http://{host}:{port}"

    def get_traces(self, service_name, limit=1):
        """
        Fetch the most recent traces for a given service.
        Returns the raw list of trace dicts from Jaeger.
        """
        response = requests.get(
            f"{self.base_url}/api/traces",
            params={
                "service": service_name,
                "limit": limit
            }
        )

        # If Jaeger returned an error, raise it immediately
        response.raise_for_status()

        data = response.json()

        # "data" is the list of traces Jaeger found
        return data["data"]

    def get_latest_trace(self, service_name):
        """
        Convenience method — just get the single most recent trace.
        This is what our tests will use most of the time.
        """
        traces = self.get_traces(service_name, limit=1)

        if not traces:
            raise ValueError(
                f"No traces found for service '{service_name}'. "
                f"Did you fire a request to the service first?"
            )

        # traces[0] is the most recent one
        return traces[0]

        # add this method inside the JaegerClient class
    def get_trace_by_id(self, trace_id):
        """
        Fetch one specific trace by its exact trace ID.
        Returns the complete trace dict with all spans.
        This is more reliable than get_latest_trace() because
        it targets exactly the trace we want by ID.
        """
        response = requests.get(
            f"{self.base_url}/api/traces/{trace_id}"
        )
        response.raise_for_status()
        data = response.json()

        if not data["data"]:
            raise ValueError(f"Trace '{trace_id}' not found in Jaeger")

        return data["data"][0]
    
    