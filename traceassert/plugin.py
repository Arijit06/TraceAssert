# traceassert/plugin.py
import time
import pytest

from traceassert.jaeger_client import JaegerClient
from traceassert.models import Trace
from traceassert.assertions import TraceAssertions


class TraceAssertFactory:
    """
    Finds the trace produced by your request and waits until
    its span count stabilises before returning it.

    Pattern:
        factory = trace_assert("service-a")
        factory.capture()
        requests.get("http://localhost:5000/order")
        ta = factory.fetch(expected_spans=7)
        ta.assert_span_count(7)
    """

    def __init__(self, service_name):
        self._service_name = service_name
        self._client = JaegerClient()
        self._known_ids = set()

    def capture(self):
        """
        Call BEFORE firing your request.
        Snapshots all currently known trace IDs so we can
        identify the new one that appears after your request.
        """
        try:
            existing = self._client.get_traces(
                self._service_name, limit=20
            )
            self._known_ids = {t["traceID"] for t in existing}
        except Exception:
            self._known_ids = set()
        return self

    def fetch(self, timeout_seconds=15, expected_spans=None):
        """
        Call AFTER firing your request.

        How it works:
          Loop 1 — polls Jaeger search every 0.9s looking for a
                   trace ID that was not in our capture() snapshot.
                   Stops the moment a new ID appears.

          Loop 2 — polls that specific trace by ID every 0.9s.
                   Counts spans on each fetch.
                   Declares stable when two consecutive fetches
                   return the same count AND that count matches
                   expected_spans (if provided).

        Why 0.9s poll interval:
          BatchSpanProcessor flushes every ~500ms by default.
          Polling at 0.9s guarantees each poll spans at least
          one full flush cycle — preventing false stable readings
          where two polls land in the same flush window.

        Why expected_spans matters:
          On slow CI, flush intervals can stretch to 1200ms+.
          A partial trace with 4 spans might match twice before
          the remaining spans arrive — a false stable reading.
          Passing expected_spans=7 means we only declare stable
          when count is both unchanging AND correct.

        timeout_seconds:
          Maximum time to wait before giving up entirely.
          15 seconds is generous even for the slowest CI machines.
          In practice on healthy systems this resolves in 2-4s.

        expected_spans:
          How many spans you expect this trace to have.
          Pass this whenever you know the count upfront.
          If not passed, falls back to pure stabilisation which
          works on fast machines but can rarely false-positive
          on very slow CI.
        """
        deadline = time.time() + timeout_seconds

        # ── Loop 1: find the new trace ID ──────────────────────
        new_trace_id = None

        while time.time() < deadline:
            # Wait longer than one flush cycle before each poll
            time.sleep(0.9)

            traces = self._client.get_traces(
                self._service_name, limit=20
            )

            for raw in traces:
                if raw["traceID"] not in self._known_ids:
                    new_trace_id = raw["traceID"]
                    break

            if new_trace_id:
                break

        if not new_trace_id:
            raise ValueError(
                f"No new trace appeared for service "
                f"'{self._service_name}' within {timeout_seconds}s. "
                f"Is the service running and instrumented?"
            )

        # ── Loop 2: poll by ID until span count stabilises ─────
        previous_span_count = -1

        while time.time() < deadline:
            time.sleep(0.9)

            try:
                raw = self._client.get_trace_by_id(new_trace_id)
            except ValueError:
                # Trace not fully indexed yet — retry
                continue

            current_span_count = len(raw["spans"])

            # Condition 1 — count must be same across two polls
            count_stable = (
                current_span_count > 0
                and current_span_count == previous_span_count
            )

            # Condition 2 — count must match expected if provided
            # This prevents false stable on slow CI where a partial
            # trace matches twice before the rest arrives
            count_correct = (
                expected_spans is None
                or current_span_count == expected_spans
            )

            if count_stable and count_correct:
                return TraceAssertions(Trace(raw))

            # Not stable yet — update and keep polling
            previous_span_count = current_span_count

        raise ValueError(
            f"Trace '{new_trace_id}' never stabilised within "
            f"{timeout_seconds}s. "
            f"Last span count was {previous_span_count}. "
            f"Expected {expected_spans}."
        )


@pytest.fixture
def trace_assert():
    """
    Pytest fixture that provides a TraceAssertFactory.

    Usage in any test file — no imports needed beyond conftest:

        def test_something(trace_assert):
            factory = trace_assert("service-a")
            factory.capture()
            requests.get("http://localhost:5000/order")
            ta = factory.fetch(expected_spans=7)
            ta.assert_span_count(7)
            ta.span("check-inventory").assert_exists()
    """
    def make(service_name):
        return TraceAssertFactory(service_name)
    return make