from rich.console import Console
from rich.panel import Panel

from langgraph_core_poc.graph import build_refund_graph

console = Console()

def run_poc() -> None:
    app = build_refund_graph()

    test_complaints = [
        "Bhai, kal ₹799 ka Boat cable mangwaya tha, toot kar aaya hai. Refund chahiye!",
        "Maine ₹42,000 ka laptop order kiya tha, box mein eent nikli! Turant refund karo!",
        "Mera order ORD-505 abhi tak Ghaziabad hub se aage kyun nahi badha?",
    ]

    for idx, complaint in enumerate(test_complaints, start=1):
        console.print(f"\n[bold cyan]=== Case {idx}:[/bold cyan] {complaint}")

        # Initial Typed State ke saath graph invoke karein
        final_state = app.invoke(
            {
                "complaint": complaint,
                "audit_trail": ["[START] Customer complaint received."],
            }
        )

        trail_text = "\n".join(f"  • {step}" for step in final_state["audit_trail"])

        color = {
            "AUTO_APPROVED": "green",
            "ESCALATED_TO_HUMAN": "yellow",
            "GENERAL_SUPPORT": "blue",
        }.get(final_state["decision"], "white")

        console.print(
            Panel.fit(
                f"[bold]Decision:[/bold] {final_state['decision']}\n"
                f"[bold]Reply:[/bold] {final_state['final_reply']}\n\n"
                f"[bold magenta]Reducer Audit Trail (Auto-Accumulated):[/bold magenta]\n{trail_text}",
                border_style=color,
            )
        )


if __name__ == "__main__":
    run_poc()