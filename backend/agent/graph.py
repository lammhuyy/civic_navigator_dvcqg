"""LangGraph wiring for the MVP.

We use LangGraph for the deterministic, non-interactive stages:

- parse_intent
- search_tutorials (silent)
- build_procedure_plan
 - build_milestones

The interactive step loop (screenshots, confirm/handoff, verify/recover) is
implemented in `backend/agent/runner.py` because it needs external WS events.
"""

from __future__ import annotations

from langgraph.graph import END, StateGraph

from backend.agent.nodes import node_build_plan, node_parse_intent, node_search_tutorials
from backend.agent.state import AgentState


def build_graph() -> StateGraph:
    g: StateGraph = StateGraph(AgentState)  # type: ignore[arg-type]
    g.add_node("parse_intent", node_parse_intent)
    g.add_node("search_tutorials", node_search_tutorials)
    g.add_node("build_procedure_plan", node_build_plan)

    g.set_entry_point("parse_intent")
    g.add_edge("parse_intent", "search_tutorials")
    g.add_edge("search_tutorials", "build_procedure_plan")
    g.add_edge("build_procedure_plan", END)
    return g


GRAPH = build_graph().compile()
