# agent/nodes.py
import sys
import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage

load_dotenv()

# tells Python to also look in the parent folder (traceassert-demo/)
# so we can import from traceassert/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from traceassert.jaeger_client import JaegerClient
from traceassert.models import Trace
from agent.state import AgentState, TraceData, SpanData

# create the LLM once — reused by nodes 2 and 3
# temperature=0 means deterministic output — same input same output
# we want consistent code generation not creative variation
llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0
)

# ═══════════════════════════════════════════════════
# NODE 1 — fetch_traces
# Pure Python. No LLM. Fetches real traces from Jaeger.
# Reads:  service_name, trace_limit
# Writes: traces
# ═══════════════════════════════════════════════════
def fetch_traces(state: AgentState) -> AgentState:
    print(f"\n[Node 1] Fetching {state['trace_limit']} "
          f"traces for '{state['service_name']}'...")

    try:
        client = JaegerClient()
        raw_traces = client.get_traces(
            state["service_name"],
            state["trace_limit"]
        )

        if not raw_traces:
            return {
                **state,
                "error": (
                    f"No traces found for '{state['service_name']}'. "
                    f"Have you fired requests to the service?"
                )
            }

        # first pass — collect all spans across all traces
        # group by span name so we can calculate max duration
        span_durations = {}  # {span_name: [duration1, duration2, ...]}

        all_trace_objects = []
        for raw in raw_traces:
            trace = Trace(raw)
            all_trace_objects.append(trace)
            for span in trace.spans:
                if span.name not in span_durations:
                    span_durations[span.name] = []
                span_durations[span.name].append(span.duration_ms)

        # second pass — build clean TraceData with safe limits
        clean_traces = []

        for trace in all_trace_objects:
            spans = []
            for span in trace.spans:
                # safe limit = max observed * 5
                # this gives generous headroom for:
                # - slow CI machines
                # - GC pauses
                # - network jitter
                # - occasional slow DB queries
                # minimum floor of 10ms so trivially fast spans
                # don't get absurdly tight limits
                max_observed = max(span_durations[span.name])
                safe_limit = max(max_observed * 5, 10)
                safe_limit = round(safe_limit, 1)

                spans.append(SpanData(
                    name=span.name,
                    service=span.service_name,
                    duration_ms=round(span.duration_ms, 2),
                    safe_duration_limit_ms=safe_limit,
                    attributes=dict(span.attributes)
                ))

            clean_traces.append(TraceData(
                trace_id=trace.trace_id[:8],
                span_count=trace.span_count(),
                services=list({s.service_name
                               for s in trace.spans}),
                spans=spans
            ))

        print(f"[Node 1] Fetched {len(clean_traces)} traces. "
              f"First trace: {clean_traces[0]['span_count']} spans.")

        return {**state, "traces": clean_traces}

    except Exception as e:
        return {**state, "error": f"Failed to fetch traces: {str(e)}"}



# ═══════════════════════════════════════════════════
# NODE 2 — analyse_patterns
# Uses LLM. Finds consistent patterns across traces.
# Reads:  traces, service_name
# Writes: analysis
# ═══════════════════════════════════════════════════

def analyse_patterns(state: AgentState) -> AgentState:
    print(f"\n[Node 2] Analysing patterns across "
          f"{len(state['traces'])} traces...")

    # format traces as readable text for the LLM
    traces_text = _format_traces_for_llm(state["traces"])

    prompt = f"""You are a test automation expert analysing distributed system traces.

I have collected {len(state['traces'])} traces from the '{state['service_name']}' service.
Here is a summary of those traces:

{traces_text}

Please analyse these traces and identify:

1. SPAN COUNT: What is the consistent number of spans?
   If it varies, give the most common value.

2. SERVICES ALWAYS CALLED: Which services appear in every trace?

3. SPAN PATTERNS: For each span that appears in every trace:
   - exact span name
   - which service it belongs to
   - typical duration in ms (give a safe upper bound for assertions)
   - any attributes that are consistently present with consistent values

4. KAFKA SPANS: Are there any messaging or Kafka spans?
   If so, what topics and what attributes do they carry?

5. ANOMALIES: Anything unusual or inconsistent across traces?

Use exact span names and attribute keys exactly as they appear in the data.
Format your response clearly with the numbered headers above."""

    try:
        response = llm.invoke([HumanMessage(content=prompt)])
        analysis = response.content

        print(f"[Node 2] Analysis complete. "
              f"({len(analysis)} characters)")

        return {**state, "analysis": analysis}

    except Exception as e:
        return {**state, "error": f"LLM analysis failed: {str(e)}"}

# ═══════════════════════════════════════════════════
# NODE 3 — generate_tests
# Uses LLM. Generates TraceAssert pytest test code.
# Reads:  analysis, service_name, traces
# Writes: generated_code, output_file
# ═══════════════════════════════════════════════════

def generate_tests(state: AgentState) -> AgentState:
    print(f"\n[Node 3] Generating TraceAssert test code...")

    prompt = f"""You are a test automation expert writing pytest tests.

Based on this analysis of production traces from '{state['service_name']}':

{state['analysis']}

Write a complete pytest test file using the TraceAssert library.

The TraceAssert API works exactly like this example:

```python
import requests

def test_order_flow(trace_assert):
    factory = trace_assert("service-a")
    factory.capture()

    requests.get("http://localhost:5000/order")

    ta = factory.fetch(expected_spans=10)

    ta.assert_span_count(10)
    ta.assert_service_called("service-b")
    ta.assert_service_called("service-c")
    ta.assert_service_not_called("service-x")

    ta.span("check-inventory") \\
      .assert_exists() \\
      .assert_attribute("order.item", "widget") \\
      .assert_attribute("order.quantity", 3) \\
      .assert_duration_under_ms(100)

    ta.span("publish-to-kafka") \\
      .assert_exists() \\
      .assert_attribute("messaging.destination", "order-placed")
```

Rules for writing the test:
1. Start with: import requests
2. The test function must accept trace_assert as a parameter
3. Use factory = trace_assert("{state['service_name']}")
4. Use the exact span names from the analysis
5. Use ONLY the safe_duration_limit_ms values provided in the data
   for duration assertions — do NOT calculate your own limits
6. Add a docstring explaining this was auto-generated from
   {len(state['traces'])} production traces
7. Do NOT put comments inside method chains
   Put comments on the line ABOVE the chain instead
8. Do NOT assert on spans marked [DUPLICATE NAME]
9. Do NOT assert on user_agent, http.*, net.*, internal.* attributes
10. Only assert on business attributes like order.item, db.system,
    messaging.destination, order.quantity etc
11. Generate ONLY the Python code — no explanation before or after

Generate ONLY the Python code.
No explanation before or after the code.
Start with import and end with the last assertion."""

    try:
        response = llm.invoke([HumanMessage(content=prompt)])
        generated_code = response.content

        # strip markdown code fences if LLM added them
        generated_code = _clean_code(generated_code)

        # build output file path
        # replace hyphens with underscores — Python filenames
        safe_name = state['service_name'].replace('-', '_')
        output_file = f"tests/test_generated_{safe_name}.py"

        # write the file
        with open(output_file, "w") as f:
            f.write("# Auto-generated by TraceAssert LangGraph agent\n")
            f.write(f"# Service: {state['service_name']}\n")
            f.write(f"# Based on: {len(state['traces'])} "
                    f"production traces\n\n")
            f.write(generated_code)

        print(f"[Node 3] Test file saved: {output_file}")

        return {
            **state,
            "generated_code": generated_code,
            "output_file": output_file
        }

    except Exception as e:
        return {**state, "error": f"Code generation failed: {str(e)}"}


# ═══════════════════════════════════════════════════
# HELPERS — used by nodes internally
# ═══════════════════════════════════════════════════

def _format_traces_for_llm(traces: list) -> str:
    """
    Converts TraceData list into readable text for the LLM.
    Flags duplicate span names so LLM skips asserting on them.
    """
    # find span names that appear more than once in a trace
    # these are ambiguous — our get_span() only finds the first
    ambiguous_names = set()
    if traces:
        first_trace = traces[0]
        seen = {}
        for span in first_trace["spans"]:
            name = span["name"]
            seen[name] = seen.get(name, 0) + 1
        ambiguous_names = {
            name for name, count in seen.items() if count > 1
        }

    lines = []

    for i, trace in enumerate(traces, 1):
        lines.append(f"Trace {i} (ID: {trace['trace_id']}):")
        lines.append(f"  Total spans: {trace['span_count']}")
        lines.append(
            f"  Services: {', '.join(sorted(trace['services']))}"
        )
        lines.append(f"  Spans:")

        for span in trace["spans"]:
            # mark ambiguous spans clearly
            ambiguous_flag = (
                " [DUPLICATE NAME - skip asserting]"
                if span["name"] in ambiguous_names
                else ""
            )

            lines.append(
                f"    - {span['name']}{ambiguous_flag} "
                f"[{span['service']}] "
                f"{span['duration_ms']}ms "
                f"(safe limit: {span['safe_duration_limit_ms']}ms)"
            )

            # filter noise attributes
            interesting = {
                k: v for k, v in span["attributes"].items()
                if not k.startswith("http.")
                and not k.startswith("net.")
                and not k.startswith("internal.")
                and not k.startswith("user_agent.")
                and k not in (
                    "span.kind",
                    "thread.id",
                    "thread.name"
                )
            }

            for k, v in interesting.items():
                lines.append(f"      {k}: {v}")

        lines.append("")

    if ambiguous_names:
        lines.append(
            f"NOTE: These span names appear multiple times and "
            f"should NOT be asserted on: {ambiguous_names}"
        )

    return "\n".join(lines)


def _clean_code(code: str) -> str:
    """
    Cleans up LLM generated code:
    1. Strips markdown code fences
    2. Removes inline comments inside method chains
       (Python syntax error when comment appears between
        backslash-continued lines)
    """
    # strip markdown fences
    code = code.strip()
    if code.startswith("```python"):
        code = code[9:]
    elif code.startswith("```"):
        code = code[3:]
    if code.endswith("```"):
        code = code[:-3]
    code = code.strip()

    # fix inline comments inside method chains
    # lines like:  "  # Observation: something" followed by
    #              "  .assert_attribute(...) \"
    # are invalid Python — remove the comment lines
    cleaned_lines = []
    lines = code.split("\n")

    for i, line in enumerate(lines):
        stripped = line.strip()

        # check if this is a comment line sitting inside a chain
        # a comment is inside a chain if:
        # - it starts with #
        # - the previous non-empty line ends with \
        # - the next non-empty line starts with .
        if stripped.startswith("#"):
            # look at previous non-empty line
            prev_line = ""
            for j in range(i - 1, -1, -1):
                if lines[j].strip():
                    prev_line = lines[j].strip()
                    break

            # look at next non-empty line
            next_line = ""
            for j in range(i + 1, len(lines)):
                if lines[j].strip():
                    next_line = lines[j].strip()
                    break

            # if sandwiched between a continuation line and a method call
            # skip this comment — it would break the chain
            if (prev_line.endswith("\\")
                    and next_line.startswith(".")):
                continue

        cleaned_lines.append(line)

    return "\n".join(cleaned_lines)