import os
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from langchain_core.runnables import RunnableLambda
from langgraph.graph import StateGraph, END

# LIVE MODE ONLY - NO TEST / NO SIMULATION
LIVE_MODE = os.getenv("LIVE_MODE", "true").lower() == "true"
if not LIVE_MODE:
    raise RuntimeError("LIVE_MODE must be true.")

# Banking rails - values come from Render Environment Variables, never hardcoded in code
# PRIMARY: First Hawaiian Bank - ISO 20022 - collect-only, inbound-only
# FAILOVER: Kauai Federal Credit Union - automatic backup, never inactive
PRIMARY_RAIL = "FIRST_HAWAIIAN_BANK"
FAILOVER_RAIL = "KAUAI_FEDERAL_CREDIT_UNION"

class PaymentState(BaseModel):
    amount: float = Field(ge=0)
    currency: str = "USD"
    source: str = "unclaimed_property"
    rail_used: str = ""
    status: str = "pending"
    timestamp: str = ""

def do_no_harm_check(state: PaymentState) -> PaymentState:
    # LAW 1: Do No Harm
    # LAW 2: Follow the laws of the land, in whatever country it comes upon
    if state.amount < 0:
        raise ValueError("Amount cannot be negative.")
    return state

def route_to_primary(state: PaymentState) -> PaymentState:
    # Primary rail first - First Hawaiian Bank
    primary_configured = bool(os.getenv("FIRST_HAWAIIAN_ACCOUNT"))
    if primary_configured:
        state.rail_used = PRIMARY_RAIL
        state.status = "routed_to_primary_collect_only"
    else:
        # Automatic failover - Kauai Federal
        state.rail_used = FAILOVER_RAIL
        state.status = "routed_to_failover_collect_only"
    state.timestamp = datetime.now(timezone.utc).isoformat()
    return state

def build_graph():
    graph = StateGraph(PaymentState)
    graph.add_node("guardrail", RunnableLambda(lambda s: do_no_harm_check(PaymentState(**s) if isinstance(s, dict) else s)))
    graph.add_node("route", RunnableLambda(lambda s: route_to_primary(PaymentState(**s) if isinstance(s, dict) else s)))
    graph.set_entry_point("guardrail")
    graph.add_edge("guardrail", "route")
    graph.add_edge("route", END)
    return graph.compile()

banking_rail = build_graph()
