import asyncio
import time
from collections.abc import AsyncGenerator
from typing import Any

from rich.console import Console
from rich.panel import Panel

from langgraph_core_poc.order_machine_graph import build_order_state_machine
from langgraph_core_poc.order_machine_nodes import GatewayMode

console = Console()

# Sirf in 5 business nodes ke events frontend ko dikhane hain (internal LangGraph noise filter out!)
TRACKED_NODES = {
    "classify",
    "track_order",
    "execute_upi_refund",
    "escalate_refund",
    "general_support",
}

NODE_LABELS = {
    "classify": "Gemini 2.5 Flash intent & order classify kar raha hai...",
    "track_order": "Order delivery status fetch ho raha hai...",
    "execute_upi_refund": "UPI Refund Gateway call ho raha hai...",
    "escalate_refund": "Finance Team ko priority ticket bheja ja raha hai...",
    "general_support": "General support response tayar ho raha hai...",
}


async def stream_order_workflow(
    user_message: str,
    gateway_mode: GatewayMode = "transient_fail",
    max_retries: int = 3,
) -> AsyncGenerator[dict[str, Any], None]:
    """
    LangGraph ke `astream_events(..., version="v2")` ko wrap karke
    clean, frontend-ready JSON events yield karta hai.
    """
    app = build_order_state_machine()
    started_at = time.perf_counter()

    initial_state = {
        "user_message": user_message,
        "gateway_mode": gateway_mode,
        "max_retries": max_retries,
        "audit_trail": ["[START] Streaming workflow triggered."],
    }

    # version="v2" modern LangGraph ka standard stable event protocol hai
    async for event in app.astream_events(
        initial_state,
        config={"recursion_limit": 10},
        version="v2",
    ):
        kind = event["event"]
        name = event["name"]
        elapsed_ms = round((time.perf_counter() - started_at) * 1000)

        # 1. Jab hamara koi business node START ho
        if kind == "on_chain_start" and name in TRACKED_NODES:
            yield {
                "type": "node_start",
                "node": name,
                "label": NODE_LABELS.get(name, f"Running {name}..."),
                "elapsed_ms": elapsed_ms,
            }

        # 2. Jab hamara koi business node FINISH ho (uski state update ke saath)
        elif kind == "on_chain_end" and name in TRACKED_NODES:
            output = event["data"].get("output") or {}
            # Sirf clean summary fields bhejte hain taaki payload lightweight rahe
            latest_log = ""
            if isinstance(output, dict) and output.get("audit_trail"):
                latest_log = output["audit_trail"][-1]

            yield {
                "type": "node_end",
                "node": name,
                "elapsed_ms": elapsed_ms,
                "retry_count": output.get("retry_count") if isinstance(output, dict) else None,
                "refund_status": output.get("refund_status") if isinstance(output, dict) else None,
                "log": latest_log,
            }

        # 3. Jab poora StateGraph ("LangGraph") khatam ho jaye
        elif kind == "on_chain_end" and name == "LangGraph":
            final_state = event["data"].get("output") or {}
            yield {
                "type": "complete",
                "elapsed_ms": elapsed_ms,
                "intent": final_state.get("intent"),
                "final_reply": final_state.get("final_reply", ""),
                "audit_trail": final_state.get("audit_trail", []),
            }


# =========================================================
# STANDALONE TERMINAL TEST (Block 7 Proof before FastAPI)
# =========================================================
async def _demo_cli() -> None:
    query = "Order ORD-101 ke Boat Airdopes kharab nikle, UPI refund kar do."
    console.print(f"\n[bold cyan]Customer:[/bold cyan] {query}")
    console.print("[dim]Live Node-by-Node Stream (gateway_mode='transient_fail'):[/dim]\n")

    async for evt in stream_order_workflow(query, gateway_mode="transient_fail"):
        t = evt["elapsed_ms"]
        if evt["type"] == "node_start":
            console.print(f"  [yellow]+{t:>5} ms[/yellow]  ▶ [bold]{evt['node']}[/bold] — {evt['label']}")
        elif evt["type"] == "node_end":
            console.print(f"  [green]+{t:>5} ms[/green]  ✔ [bold]{evt['node']}[/bold] — {evt['log']}")
        elif evt["type"] == "complete":
            console.print(
                Panel.fit(
                    f"[bold green]Workflow Complete in {t} ms![/bold green]\n"
                    f"[bold]Final Reply:[/bold] {evt['final_reply']}",
                    border_style="green",
                )
            )


if __name__ == "__main__":
    asyncio.run(_demo_cli())