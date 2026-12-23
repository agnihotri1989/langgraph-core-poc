from typing import Literal
from langgraph.graph import END, START, StateGraph
from rich.console import Console
from rich.panel import Panel

from langgraph_core_poc.order_machine_nodes import (
    OrderMachineState,
    classify_order_node,
    escalate_refund_node,
    execute_upi_refund_node,
    general_support_node,
    track_order_node,
)

console = Console()


# =========================================================
# 1. CONDITIONAL EDGE #1: MULTI-BRANCH INTENT ROUTER
# =========================================================
def route_after_classify(
    state: OrderMachineState,
) -> Literal["track_order", "execute_upi_refund", "general_support"]:
    """Classify hone ke baad customer ko 3 mein se sahi branch par bhejta hai."""
    intent = state.get("intent", "general")
    if intent == "track_order":
        return "track_order"
    if intent == "upi_refund":
        return "execute_upi_refund"
    return "general_support"


# =========================================================
# 2. CONDITIONAL EDGE #2: CYCLIC FAIL / RETRY ROUTER
# =========================================================
def route_after_refund(
    state: OrderMachineState,
) -> Literal["retry_refund", "escalate_refund", "done"]:
    """
    Cyclic Loop Controller:
    - Success -> Graph END
    - Failed & retry_count < max_retries -> Wapas `execute_upi_refund` par LOOP!
    - Failed & retry_count >= max_retries -> Safety Net (`escalate_refund`) par bhejo
    """
    if state.get("refund_status") == "success":
        return "done"

    retries = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)

    if retries < max_retries:
        return "retry_refund"

    return "escalate_refund"



def build_order_state_machine(checkpointer=None):
    builder = StateGraph(OrderMachineState)

    # Nodes register karein
    builder.add_node("classify", classify_order_node)
    builder.add_node("track_order", track_order_node)
    builder.add_node("execute_upi_refund", execute_upi_refund_node)
    builder.add_node("escalate_refund", escalate_refund_node)
    builder.add_node("general_support", general_support_node)


    # Entry Point
    builder.add_edge(START, "classify")

    # Branching Edge (1 -> 3 paths)
    builder.add_conditional_edges(
        "classify",
        route_after_classify,
        {
            "track_order": "track_order",
            "execute_upi_refund": "execute_upi_refund",
            "general_support": "general_support",
        },
    )

    # Cyclic Fail/Retry Edge (execute_upi_refund khud par loop kar sakta hai!)
    builder.add_conditional_edges(
        "execute_upi_refund",
        route_after_refund,
        {
            "retry_refund": "execute_upi_refund",  # <-- LOOP BACK!
            "escalate_refund": "escalate_refund",  # <-- SAFETY NET!
            "done": END,
        }
    )

    # Terminal Edges
    builder.add_edge("track_order", END)
    builder.add_edge("escalate_refund", END)
    builder.add_edge("general_support", END)

    return builder.compile(checkpointer=checkpointer)


# =========================================================
# 4. LIVE PROOF CLI: 3 REAL-WORLD SCENARIOS
# =========================================================
def run_state_machine_poc() -> None:
    app = build_order_state_machine()

    scenarios = [
        (
            "Scenario 1: Order Tracking Branch (No Loop)",
            "Bhai mera order ORD-101 abhi kahan pahuncha hai?",
            "healthy",
        ),
        (
            "Scenario 2: Transient Bank Glitch (Fails x2 -> Recovers on Attempt #3!)",
            "Order ORD-101 ke Boat Airdopes kharab nikle, UPI refund kar do.",
            "transient_fail",
        ),
        (
            "Scenario 3: Full UPI Outage (Fails x3 -> Safe Human Escalation!)",
            "Order ORD-102 ka mechanical keyboard toot gaya hai, turant refund chahiye.",
            "always_fail",
        ),
    ]

    for title, message, mode in scenarios:
        console.rule(f"[bold cyan]{title}[/bold cyan]")
        console.print(f"[dim]Customer:[/dim] {message}")

        # Production Guardrail: `recursion_limit` infinite loops ke khilaaf hard circuit breaker hai
        final_state = app.invoke(
            {
                "user_message": message,
                "gateway_mode": mode,
                "max_retries": 3,
                "audit_trail": ["[START] Support request received."],
            },
            config={"recursion_limit": 10},
        )

        trail = "\n".join(f"  • {step}" for step in final_state["audit_trail"])
        status = final_state.get("refund_status", "n/a")
        border = "green" if status == "success" or final_state.get("intent") == "track_order" else "yellow"

        console.print(
            Panel.fit(
                f"[bold]Intent:[/bold] {final_state.get('intent')} | "
                f"[bold]Retries Used:[/bold] {final_state.get('retry_count', 0)}/{final_state.get('max_retries', 3)}\n"
                f"[bold]Final Reply:[/bold] {final_state.get('final_reply')}\n\n"
                f"[bold magenta]State Machine Audit Trail (Reducer):[/bold magenta]\n{trail}",
                border_style=border,
            )
        )


if __name__ == "__main__":
    run_state_machine_poc()

