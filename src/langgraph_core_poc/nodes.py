from dotenv import load_dotenv
from google import genai
from google.genai import types

from langgraph_core_poc.state import RefundState, TriageExtraction


load_dotenv()

# Official Gemini client (.env se GEMINI_API_KEY automatic utha lega)
gemini_client = genai.Client()

def triage_node(state: RefundState) -> dict:
    """Node 1 (AI Brain): Gemini 3.5 Flash lite complaint padh kar category aur amount nikaalta hai."""
    prompt = (
        "Tum ek Indian e-commerce triage assistant ho. "
        "Neeche di gayi customer complaint se exact category, amount (INR mein), aur short reason nikalo.\n\n"
        f"Complaint: {state['complaint']}"
    )

    response = gemini_client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=TriageExtraction,
        ),
    )

    extracted = TriageExtraction.model_validate_json(response.text)


    return {
        "category": extracted.category,
        "amount_inr": extracted.amount_inr,
        "short_reason": extracted.short_reason,
        # Sirf 1 item bhej rahe hain -> Reducer ise existing list mein APPEND karega
        "audit_trail": [
            f"[triage_node] Gemini detected category='{extracted.category}', amount=₹{extracted.amount_inr:.0f}"
        ],
    }
    
def auto_approve_node(state: RefundState) -> dict:
    """Node 2: Chhote refund (<= ₹2,000) bina wait ke instant UPI refund approve karta hai."""
    amount = state["amount_inr"]
    return {
        "decision": "AUTO_APPROVED",
        "final_reply": (
            f"Aapka ₹{amount:.0f} ka refund automatically approve ho gaya hai. "
            "2 ghante mein aapke UPI account mein credit ho jayega."
        ),
        "audit_trail": [
            f"[auto_approve_node] ₹{amount:.0f} <= ₹2,000 rule pass -> Instant UPI refund triggered."
        ],
    }


def escalate_human_node(state: RefundState) -> dict:
    """Node 3: Bade refund (> ₹2,000) safety ke liye Senior Manager ko bhejta hai."""
    amount = state["amount_inr"]
    return {
        "decision": "ESCALATED_TO_HUMAN",
        "final_reply": (
            f"₹{amount:.0f} high-value refund hai, isliye humne aapka case Senior Support Manager "
            "ko priority par bhej diya hai. Aapko 4 ghante mein call aayega."
        ),
        "audit_trail": [
            f"[escalate_human_node] ₹{amount:.0f} > ₹2,000 threshold -> Escalated for human review."
        ],
    }

def general_reply_node(state: RefundState) -> dict:
    """Node 4: Non-refund (tracking/general) queries ko clean response deta hai."""
    return {
        "decision": "GENERAL_SUPPORT",
        "final_reply": (
            f"Aapki request ('{state['short_reason']}') note kar li gayi hai. "
            "Aap app ke 'My Orders' section mein live tracking dekh sakte hain."
        ),
        "audit_trail": [
            f"[general_reply_node] Non-refund category ('{state['category']}') handled directly."
        ],
    }

 
