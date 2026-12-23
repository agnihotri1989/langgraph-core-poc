import operator
import time
from typing import Annotated, Literal, TypedDict

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

load_dotenv()

gemini_client = genai.Client()

# Chhota in-memory order store (Zero DB overengineering for PoC)
MOCK_ORDERS = {
    "ORD-101": {"item": "Boat Airdopes", "status": "Out for delivery in Ghaziabad", "amount_inr": 1299.0},
    "ORD-102": {"item": "Mechanical Keyboard", "status": "Delivered yesterday", "amount_inr": 1850.0},
}

IntentType = Literal["track_order", "upi_refund", "general"]
GatewayMode = Literal["healthy", "transient_fail", "always_fail"]
RefundStatus = Literal["pending", "success", "failed"]


# =========================================================
# 1. GEMINI STRICT JSON SCHEMA (Intent & Entity Extraction)
# =========================================================
# jab LLM Gemini user ka message read karta hain to wo ye class return kar deta hain 
class OrderIntent(BaseModel):
    intent: IntentType = Field(
        description="'track_order' agar delivery status pucha hai, 'upi_refund' agar refund maanga hai, warna 'general'"
    )
    order_id: str = Field(
        default="UNKNOWN",
        description="Message mein diya Order ID (jaise 'ORD-101'), agar nahi hai toh 'UNKNOWN'",
    )
    amount_inr: float = Field(
        default=0.0,
        ge=0.0,
        description="Refund/Order amount INR mein agar mentioned ho, warna 0.0",
    )


# =========================================================
# 2. EXTENDED TYPED STATE (With Retry Loop Counters + Reducer)
# =========================================================
class OrderMachineState(TypedDict, total=False):
    user_message: str
    intent: IntentType
    order_id: str
    amount_inr: float

    # Fail / Retry Loop controls (State ke andar hi safe!)
    gateway_mode: GatewayMode
    retry_count: int
    max_retries: int
    refund_status: RefundStatus
    last_error: str

    final_reply: str
    # Reducer: Har node aur har retry attempt ka log bina mitaye judta jayega
    audit_trail: Annotated[list[str], operator.add]


# =========================================================
# 3. NODE 1: AI BRAIN (Gemini 2.5 Flash Classifier)
# =========================================================
def classify_order_node(state: OrderMachineState) -> dict:
    """User message padh kar intent, order_id, aur amount nikaalta hai."""
    prompt = (
        "Tum ek Indian e-commerce order support classifier ho. "
        "Customer ke message se exact intent, order_id (e.g. ORD-101), aur amount_inr nikalo.\n\n"
        f"Customer Message: {state['user_message']}"
    )

    response = gemini_client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=OrderIntent,
            temperature=0.0,
        ),
    )

    parsed = OrderIntent.model_validate_json(response.text)

    # Agar user ne amount nahi likha par order_id DB mein hai, toh DB se amount utha lo
    amount = parsed.amount_inr
    order_key = parsed.order_id.strip().upper()
    if amount == 0.0 and order_key in MOCK_ORDERS:
        amount = MOCK_ORDERS[order_key]["amount_inr"]

    return {
        "intent": parsed.intent,
        "order_id": order_key,
        "amount_inr": amount,
        "retry_count": 0,
        "max_retries": state.get("max_retries", 3),
        "refund_status": "pending",
        "audit_trail": [
            f"[classify_order_node] intent='{parsed.intent}', order_id='{order_key}', amount=₹{amount:.0f}"
        ],
    }

# =========================================================
# 4. BRANCH A: ORDER TRACKING NODE
# =========================================================
def track_order_node(state: OrderMachineState) -> dict:
    """Order ID check karke live delivery status deta hai."""
    order_id = state.get("order_id", "UNKNOWN")
    order = MOCK_ORDERS.get(order_id)

    if not order:
        reply = f"Order '{order_id}' system mein nahi mila. Kripya sahi Order ID (jaise ORD-101) share karein."
        log = f"[track_order_node] Order '{order_id}' not found."
    else:
        reply = f"Order {order_id} ({order['item']}) ka current status: {order['status']}."
        log = f"[track_order_node] Fetched status for {order_id}."

    return {"final_reply": reply, "audit_trail": [log]}

# =========================================================
# 5. BRANCH B: FLAKY UPI REFUND NODE (Supports Retry Loop!)
# =========================================================
def execute_upi_refund_node(state: OrderMachineState) -> dict:
    """
    UPI Refund Gateway call karta hai.
    - 'healthy':        Attempt #1 par hi pass
    - 'transient_fail': Attempt #1 aur #2 fail, Attempt #3 par pass (Retry recovery proof!)
    - 'always_fail':    Saare attempts fail (Max retries -> Escalation proof!)
    """
    attempt = state.get("retry_count", 0) + 1
    mode = state.get("gateway_mode", "healthy")
    order_id = state.get("order_id", "UNKNOWN")
    amount = state.get("amount_inr", 0.0)

    # Backoff: 1st attempt instant, retry par thoda wait (0.4s, 0.8s...)
    if attempt > 1:
        time.sleep(0.4 * (attempt - 1))

    should_fail = (mode == "always_fail") or (mode == "transient_fail" and attempt < 3)

    if should_fail:
        error_msg = f"504 Bank UPI Gateway Timeout (Attempt #{attempt})"
        return {
            "retry_count": attempt,
            "refund_status": "failed",
            "last_error": error_msg,
            "audit_trail": [f"[execute_upi_refund_node] ❌ {error_msg}"],
        }

    return {
        "retry_count": attempt,
        "refund_status": "success",
        "last_error": "",
        "final_reply": (
            f"Badhai ho! Order {order_id} ka ₹{amount:.0f} UPI refund "
            f"(Attempt #{attempt} par) successfully process ho gaya hai."
        ),
        "audit_trail": [
            f"[execute_upi_refund_node] ✅ UPI Refund ₹{amount:.0f} succeeded on Attempt #{attempt}!"
        ],
    }

# =========================================================
# 6. ESCALATION NODE (Safety Net jab saare retries khatam hon)
# =========================================================
def escalate_refund_node(state: OrderMachineState) -> dict:
    """Max retries exhaust hone par gracefully human finance team ko ticket bhejta hai."""
    order_id = state.get("order_id", "UNKNOWN")
    amount = state.get("amount_inr", 0.0)
    retries = state.get("retry_count", 0)

    return {
        "final_reply": (
            f"UPI Bank server abhi down hai ({retries} attempts fail hue). "
            f"Humne Order {order_id} (₹{amount:.0f}) ke liye priority ticket #FIN-{order_id} "
            "Finance Team ko bhej diya hai — 2 ghante mein manual refund ho jayega."
        ),
        "audit_trail": [
            f"[escalate_refund_node] 🚨 Max retries ({retries}) reached -> Escalated to Finance Team."
        ],
    }


# =========================================================
# 7. BRANCH C: GENERAL SUPPORT NODE
# =========================================================
def general_support_node(state: OrderMachineState) -> dict:
    """Non-order/general sawalon ka polite jawab deta hai."""
    return {
        "final_reply": "Aapki query note kar li gayi hai. Kisi order ya refund ke liye apna Order ID share karein.",
        "audit_trail": ["[general_support_node] Handled general support query."],
    }

# to test it 
## Test 1: Live Gemini classifier check
# uv run python -c "from langgraph_core_poc.order_machine_nodes import classify_order_node; print(classify_order_node({'user_message': 'Order ORD-101 ka refund chahiye, kharab aaya hai'}))"

# Test 2: Flaky UPI node fail aur retry_count increment check
# uv run python -c "from langgraph_core_poc.order_machine_nodes import execute_upi_refund_node; print(execute_upi_refund_node({'order_id': 'ORD-101', 'amount_inr': 1299, 'gateway_mode': 'transient_fail', 'retry_count': 0}))"
#
#
#
#