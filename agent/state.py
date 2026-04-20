# agent/state.py
from typing import TypedDict, List, Optional


class SpanData(TypedDict):
    name: str
    service: str
    duration_ms: float
    safe_duration_limit_ms: float
    attributes: dict


class TraceData(TypedDict):
    """
    Represents one complete trace extracted from Jaeger.
    This is what we pass to the LLM — not raw JSON.
    """
    trace_id: str
    span_count: int
    services: List[str]
    spans: List[SpanData]


class AgentState(TypedDict):
    """
    The shared whiteboard all nodes read from and write to.

    Set at start by run.py:
        service_name  — which service to analyse
        trace_limit   — how many traces to fetch

    Written by Node 1 (fetch_traces):
        traces        — list of clean TraceData objects

    Written by Node 2 (analyse_patterns):
        analysis      — LLM's pattern analysis as text

    Written by Node 3 (generate_tests):
        generated_code — the pytest code as a string
        output_file    — path where the file was saved

    Written by any node on failure:
        error         — error message, causes graph to stop
    """
    service_name: str
    trace_limit: int
    traces: Optional[List[TraceData]]
    analysis: Optional[str]
    generated_code: Optional[str]
    output_file: Optional[str]
    error: Optional[str]