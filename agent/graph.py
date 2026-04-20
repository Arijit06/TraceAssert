# agent/graph.py
from langgraph.graph import StateGraph, END
from agent.state import AgentState
from agent.nodes import fetch_traces, analyse_patterns, generate_tests


def build_graph():
    """
    Wires the three nodes into a graph.

    Flow:
        START
          ↓
        fetch_traces
          ↓ (error) → END
          ↓ (ok)
        analyse_patterns
          ↓ (error) → END
          ↓ (ok)
        generate_tests
          ↓
        END
    """

    # create graph using AgentState as the state type
    graph = StateGraph(AgentState)

    # register the three nodes
    graph.add_node("fetch_traces", fetch_traces)
    graph.add_node("analyse_patterns", analyse_patterns)
    graph.add_node("generate_tests", generate_tests)

    # entry point — where the graph starts
    graph.set_entry_point("fetch_traces")

    # after fetch_traces:
    # if error field is set → go to END
    # otherwise → go to analyse_patterns
    graph.add_conditional_edges(
        "fetch_traces",
        lambda state: "end" if state.get("error") else "continue",
        {
            "end": END,
            "continue": "analyse_patterns"
        }
    )

    # after analyse_patterns:
    # if error → END, otherwise → generate_tests
    graph.add_conditional_edges(
        "analyse_patterns",
        lambda state: "end" if state.get("error") else "continue",
        {
            "end": END,
            "continue": "generate_tests"
        }
    )

    # after generate_tests — always go to END
    graph.add_edge("generate_tests", END)

    # compile turns the definition into a runnable object
    return graph.compile()