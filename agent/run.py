# agent/run.py
import argparse
import sys
import os
from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.graph import build_graph
from agent.state import AgentState


def main():
    # parse command line arguments
    parser = argparse.ArgumentParser(
        description="TraceAssert Agent — generates tests from traces"
    )
    parser.add_argument(
        "--service",
        required=True,
        help="Service name to analyse (e.g. service-a)"
    )
    parser.add_argument(
        "--traces",
        type=int,
        default=5,
        help="Number of recent traces to fetch (default: 5)"
    )

    args = parser.parse_args()

    print(f"\nTraceAssert Agent")
    print(f"─────────────────────────────────────")
    print(f"Service:  {args.service}")
    print(f"Traces:   {args.traces}")
    print(f"─────────────────────────────────────")

    # build the compiled graph
    app = build_graph()

    # initial state — everything else starts as None
    initial_state = AgentState(
        service_name=args.service,
        trace_limit=args.traces,
        traces=None,
        analysis=None,
        generated_code=None,
        output_file=None,
        error=None
    )

    # run the graph — blocks until all nodes complete
    final_state = app.invoke(initial_state)

    print(f"\n─────────────────────────────────────")

    if final_state.get("error"):
        print(f"Agent failed:")
        print(f"  {final_state['error']}")
        sys.exit(1)
    else:
        print(f"Agent complete!")
        print(f"Test file: {final_state['output_file']}")
        print(f"\nRun it with:")
        print(f"  pytest {final_state['output_file']} -v")


if __name__ == "__main__":
    main()