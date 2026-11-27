"""LangGraph wiring: the nine nodes of ax-agent/graph.yaml in order, stopping on failure."""

from __future__ import annotations

from pathlib import Path

from langgraph.graph import END, START, StateGraph

from pipeline.nodes import NODE_FUNCS, timed
from pipeline.state import PipelineState

GRAPH_YAML = Path(__file__).resolve().parents[1] / "graph.yaml"


def graph_order() -> list[str]:
    """Read `order:` from graph.yaml without a YAML dependency."""
    order: list[str] = []
    in_order = False
    for line in GRAPH_YAML.read_text(encoding="utf-8").splitlines():
        if line.startswith("order:"):
            in_order = True
            continue
        if in_order:
            stripped = line.strip()
            if stripped.startswith("- "):
                order.append(stripped[2:].strip())
                continue
            if stripped and not line.startswith(" "):
                break
    return order


def _route(next_node: str):
    def decide(state: PipelineState) -> str:
        return END if state.get("status") == "failed" else next_node

    return decide


def build_graph():
    order = graph_order()
    if order != list(NODE_FUNCS):
        raise RuntimeError("graph_order_mismatch")
    if order.index("human_packet") > order.index("implement"):
        raise RuntimeError("human_packet_before_implement")
    graph = StateGraph(PipelineState)
    for name in order:
        graph.add_node(name, timed(name, NODE_FUNCS[name]))
    graph.add_edge(START, order[0])
    for current, following in zip(order, order[1:]):
        graph.add_conditional_edges(current, _route(following), {following: following, END: END})
    graph.add_edge(order[-1], END)
    return graph.compile()
