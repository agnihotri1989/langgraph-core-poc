from langgraph_core_poc.graph import build_refund_graph
from langgraph_core_poc.order_machine_graph import build_order_state_machine


# Dono existing Lego graphs ab LangGraph Studio ke dropdown mein dikhenge!
refund_triage_graph = build_refund_graph()
order_machine_graph = build_order_state_machine()