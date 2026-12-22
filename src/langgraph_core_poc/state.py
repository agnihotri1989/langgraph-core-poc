import operator
from typing import Annotated, Literal, TypedDict
from pydantic import BaseModel, Field


ComplaintCategory = Literal["refund", "tracking", "other"]

class TriageExtraction(BaseModel):
    """Gemini 3.5 Flash lite isi strict JSON format mein complaint ka data nikaalega."""

    category: ComplaintCategory = Field(
        description="Complaint kis type ki hai: refund, tracking, ya other"
    )
    amount_inr: float = Field(
        ge=0.0,
        description="Complaint mein mentioned amount (INR mein). Agar amount nahi hai toh 0.0",
    )
    short_reason: str = Field(description="1 chhoti line mein complaint ka summary")


class RefundState(TypedDict, total=False):
    """
    LangGraph ka Shared Typed State (Clipboard).
    - Normal fields (jaise `category`, `final_reply`) naye update se OVERWRITE hoti hain.
    - `audit_trail` par `operator.add` REDUCER laga hai -> har node ka log APPEND hoga!
    """

    complaint: str
    category: ComplaintCategory
    amount_inr: float
    short_reason: str
    decision: str
    final_reply: str
    audit_trail: Annotated[list[str], operator.add] # iska matlab hain audit_trail ek list hogi jisme sirf strings honge , ->
    # operator.add python ka plus operator hain, Annotated ka menaing list[str] se hota hain , lekin yahan second argument mein operator.add instructions ka kaam karti hain. jo ek instruction ka kaam karti hain langgraph ke liye