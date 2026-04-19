"""LangGraph wiring placeholder.

The scaffold uses a small hand-written runner in `runner.py` for simplicity.
This file exists to match the required architecture and to provide a place for
the full LangGraph implementation.
"""

from __future__ import annotations

from langgraph.graph import StateGraph

from backend.agent.state import AgentState


def build_graph() -> StateGraph:
    # Intentionally minimal in the base frame.
    return StateGraph(AgentState)  # type: ignore[arg-type]
