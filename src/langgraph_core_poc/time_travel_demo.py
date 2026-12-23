from langgraph.checkpoint.memory import MemorySaver
from rich.console import Console
from rich.panel import Panel

from langgraph_core_poc.order_machine_graph import build_order_state_machine

console = Console()


def run_time_travel_poc() -> None:
    # Checkpointer hi har Node ke baad state ka snapshot (Save Point) rakhta hai
    checkpointer = MemorySaver()
    app = build_order_state_machine(checkpointer=checkpointer)

    thread_config = {"configurable": {"thread_id": "ticket-ORD-102"}, "recursion_limit": 10}

    # 1. TIMELINE A: Bank server down tha -> 3 fails -> Human Escalation
    console.rule("[bold red]Timeline A: Bank Server Down (always_fail)[/bold red]")
    failed_result = app.invoke(
        {
            "user_message": "Order ORD-102 ka mechanical keyboard toot gaya hai, refund chahiye.",
            "gateway_mode": "always_fail",
            "max_retries": 3,
            "audit_trail": ["[START] Timeline A started."],
        },
        config=thread_config,
    )
    console.print(f"[yellow]Timeline A Outcome:[/yellow] {failed_result['final_reply']}\n")

    # 2. INSPECT CHECKPOINT HISTORY (Jaise Studio ki sidebar mein dikhta hai)
    history = list(app.get_state_history(thread_config))
    console.print(f"[cyan]Total Saved Checkpoints:[/cyan] {len(history)}")

    # Woh checkpoint dhoondho jahan `classify` khatam hua tha aur agla step `execute_upi_refund` tha
    target_checkpoint = next(
        snap for snap in history if snap.next == ("execute_upi_refund",) and snap.values.get("retry_count", 0) == 0
    )
    console.print(
        f"[magenta]⏪ Rewinding to Checkpoint ID:[/magenta] {target_checkpoint.config['configurable']['checkpoint_id']} "
        f"(Next node: {target_checkpoint.next})\n"
    )

    # 3. TIMELINE B (FORK): Us purane checkpoint par state edit karo (`gateway_mode -> healthy`)
    forked_config = app.update_state(
        target_checkpoint.config,
        {"gateway_mode": "healthy"},
    )

    # `None` pass karne ka matlab: naya input nahi, seedha forked checkpoint se RESUME karo!
    console.rule("[bold green]Timeline B (Time-Travel Fork): gateway_mode='healthy'[/bold green]")
    recovered_result = app.invoke(None, config=forked_config)

    trail = "\n".join(f"  • {step}" for step in recovered_result["audit_trail"])
    console.print(
        Panel.fit(
            f"[bold green]Recovered Reply:[/bold green] {recovered_result['final_reply']}\n\n"
            f"[bold magenta]Forked Audit Trail (Notice: Gemini classify dubara nahi chala!):[/bold magenta]\n{trail}",
            border_style="green",
        )
    )


if __name__ == "__main__":
    run_time_travel_poc()