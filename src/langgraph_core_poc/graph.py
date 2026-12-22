from typing import Literal
from langgraph.graph import END, START, StateGraph

from langgraph_core_poc.nodes import(
    auto_approve_node,
    escalate_human_node,
    general_reply_node,
    triage_node,
)

from langgraph_core_poc.state import RefundState


AUTO_REFUND_LIMIT_INR = 2000.0


def route_after_triage(
    state: RefundState,
) -> Literal["auto_approve", "escalate_human", "general_reply"]:
    """
    Conditional Edge Router:
    State ko padh kar decide karta hai ki agla kaunsa Node execute hoga.
    """
    if state.get("category") != "refund":
        return "general_reply"

    if state.get("amount_inr", 0.0) <= AUTO_REFUND_LIMIT_INR:
        return "auto_approve"

    return "escalate_human"

def build_refund_graph():
    """Saare Nodes aur Conditional Edges ko jodd kar executable graph compile karta hai."""
    builder = StateGraph(RefundState)

    # 1. Nodes register karein
    builder.add_node("triage", triage_node)
    builder.add_node("auto_approve", auto_approve_node)
    builder.add_node("escalate_human", escalate_human_node)
    builder.add_node("general_reply", general_reply_node)

    # 2. Entry point: START -> triage
    builder.add_edge(START, "triage")

  # 3. Conditional Edge: triage ke baad 3 raaste!
    builder.add_conditional_edges(
        "triage",
        route_after_triage,
        {
            "auto_approve": "auto_approve",
            "escalate_human": "escalate_human",
            "general_reply": "general_reply",
        },
    )

    # 4. Teeno worker nodes ke baad workflow END
    builder.add_edge("auto_approve", END)
    builder.add_edge("escalate_human", END)
    builder.add_edge("general_reply", END)

    return builder.compile()


