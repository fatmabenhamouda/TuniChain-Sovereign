"""Five-node LangGraph workflow for the TuniSovereign agent."""

import os
import sys
from typing import Any, Dict, List, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPOSITORY_ROOT not in sys.path:
    sys.path.insert(0, REPOSITORY_ROOT)

from agent.skills.tunisovereign_skills import (
    DarjaDialectParserSkill,
    TelemetryAnomalySkill,
    ZKContractSettlementSkill,
)
from backend.tunisovereign_core.ml_anomaly import TunisianTelemetryAnomalyEngine
from contracts.web3_zk_client import anchor_commitment_on_anvil
from mcp_server.mcp_client import call_mcp_tool


class SovereignAgentState(TypedDict, total=False):
    """Shared state passed between the five LangGraph nodes."""

    thread_id: str
    node_code: str
    darja_input: str
    moisture_pct: float
    temp_c: float
    flow_l_min: float
    telemetry_history: List[Dict[str, float]]
    parsed_intent: Dict[str, Any]
    anomaly_report: Dict[str, Any]
    mcp_allocation: Dict[str, Any]
    policy_report: Dict[str, Any]
    zk_receipt: Dict[str, Any]
    skills_trace: List[str]
    final_explanation: str
    policy_correction_count: int
    policy_correction_applied: bool
    policy_recalculation_pending: bool


def parse_darja_request(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 1: convert the Darja request into a structured intent."""
    skill = DarjaDialectParserSkill()
    return {
        "parsed_intent": skill.execute(state["darja_input"]),
        "skills_trace": state.get("skills_trace", []) + [skill.skill_name],
    }


def detect_telemetry_anomaly(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 2: combine the ML engine with the human-readable anomaly skill."""
    skill = TelemetryAnomalySkill()
    report = skill.execute(
        state["moisture_pct"], state["temp_c"], state["flow_l_min"]
    )
    ml_report = TunisianTelemetryAnomalyEngine().analyze_reading(
        state["moisture_pct"],
        state["temp_c"],
        state["flow_l_min"],
        state.get("telemetry_history"),
    )
    skill_report = dict(report)
    report.update(ml_report)
    report["is_anomaly"] = skill_report["is_anomaly"] or ml_report["is_anomaly"]
    severity_rank = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
    if severity_rank.get(skill_report["severity"], 0) > severity_rank.get(
        ml_report["severity"], 0
    ):
        report["severity"] = skill_report["severity"]
    report["anomaly_confidence"] = max(
        skill_report["anomaly_confidence"], ml_report["anomaly_confidence"]
    )
    report["skill_report"] = skill_report
    report["skill"] = skill.skill_name
    return {
        "anomaly_report": report,
        "skills_trace": state.get("skills_trace", []) + [skill.skill_name],
    }


def calculate_mcp_allocation(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 3: call the allocation tool through the MCP protocol."""
    intent = state["parsed_intent"]
    allocation = call_mcp_tool(
        "calculate_sovereign_quota_allocation",
        {
            "governorate": intent["governorate"],
            "current_metric_value": state["moisture_pct"],
            "ambient_temp_c": state["temp_c"],
            "requested_units": intent["requested_units"],
        },
    )
    return {
        "mcp_allocation": allocation,
        "skills_trace": state.get("skills_trace", [])
        + ["MCP::calculate_sovereign_quota_allocation"],
    }


def policy_self_correction_gate(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 4: call the MCP policy tool and permit one correction cycle."""
    allocation = state["mcp_allocation"]
    report = call_mcp_tool(
        "validate_sovereign_quota_compliance",
        {
            "governorate": allocation["governorate"],
            "approved_units": allocation["recommended_units"],
        },
    )
    attempts = state.get("policy_correction_count", 0)
    updates: Dict[str, Any] = {
        "policy_report": report,
        "policy_recalculation_pending": False,
        "skills_trace": state.get("skills_trace", [])
        + ["MCP::validate_sovereign_quota_compliance"],
    }

    if not report["is_compliant"] and attempts < 1:
        # Correct the requested amount, then return to the MCP allocation node.
        intent = dict(state["parsed_intent"])
        intent["requested_units"] = report["max_daily_quota"]
        updates.update(
            {
                "parsed_intent": intent,
                "policy_correction_count": attempts + 1,
                "policy_correction_applied": True,
                "policy_recalculation_pending": True,
            }
        )
    return updates


def route_after_policy_gate(
    state: SovereignAgentState,
) -> Literal["recalculate", "settle", "reject"]:
    """Choose settlement, one recalculation, or rejection."""
    if state["policy_report"]["is_compliant"]:
        return "settle"
    if state.get("policy_recalculation_pending", False):
        return "recalculate"
    return "reject"


def settle_with_zk_commitment(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 5: create the ZK receipt and pass it to the Web3.py client."""
    allocation = state["mcp_allocation"]
    intent = state["parsed_intent"]
    approved_units = allocation["recommended_units"]
    max_quota = allocation["max_daily_quota"]

    skill = ZKContractSettlementSkill()
    skill_receipt = skill.execute(
        node_code=state["node_code"],
        governorate=intent["governorate"],
        approved_units=approved_units,
        max_quota=max_quota,
        thread_id=state["thread_id"],
    )
    web3_receipt = anchor_commitment_on_anvil(
        node_code=state["node_code"],
        governorate=intent["governorate"],
        agent_thread_id=state["thread_id"],
        approved_units=approved_units,
        max_quota=max_quota,
    )
    receipt = {
        **skill_receipt,
        **web3_receipt,
        "skill": skill.skill_name,
    }
    explanation = (
        f"[TuniSovereign-AI Agent | Thread {state['thread_id']}] "
        f"Parsed request for {intent['governorate']} (Node {state['node_code']}). "
        f"Anomaly status: {state['anomaly_report']['severity']} "
        f"(confidence={state['anomaly_report']['anomaly_confidence']}). "
        f"MCP recommended {approved_units} units "
        f"(maximum quota: {max_quota}). "
        f"Policy status: {state['policy_report']['status']}. "
        f"ZK commitment: {receipt['zk_commitment_hash'][:18]}... "
        f"Transaction reference: {receipt['tx_hash'][:18]}... "
        f"Network: {receipt['network']}."
    )
    return {
        "zk_receipt": receipt,
        "final_explanation": explanation,
        "skills_trace": state.get("skills_trace", [])
        + [skill.skill_name, "Web3.py::anchor_commitment_on_anvil"],
    }


def reject_non_compliant_allocation(state: SovereignAgentState) -> Dict[str, Any]:
    """Stop settlement if the allocation remains non-compliant after correction."""
    report = state["policy_report"]
    return {
        "final_explanation": (
            "Settlement rejected: allocation remains non-compliant after "
            f"{state.get('policy_correction_count', 0)} correction attempt(s). "
            f"Policy status: {report['status']}."
        ),
        "zk_receipt": {},
        "skills_trace": state.get("skills_trace", []) + ["PolicyGate::REJECT"],
    }


def build_sovereign_agent():
    """Build and compile the five-node cyclic LangGraph state machine."""
    graph = StateGraph(SovereignAgentState)
    graph.add_node("darja_intake", parse_darja_request)
    graph.add_node("telemetry_anomaly", detect_telemetry_anomaly)
    graph.add_node("mcp_allocation", calculate_mcp_allocation)
    graph.add_node("policy_gate", policy_self_correction_gate)
    graph.add_node("zk_settlement", settle_with_zk_commitment)
    graph.add_node("policy_rejection", reject_non_compliant_allocation)

    graph.add_edge(START, "darja_intake")
    graph.add_edge("darja_intake", "telemetry_anomaly")
    graph.add_edge("telemetry_anomaly", "mcp_allocation")
    graph.add_edge("mcp_allocation", "policy_gate")
    graph.add_conditional_edges(
        "policy_gate",
        route_after_policy_gate,
        {
            "recalculate": "mcp_allocation",
            "settle": "zk_settlement",
            "reject": "policy_rejection",
        },
    )
    graph.add_edge("zk_settlement", END)
    graph.add_edge("policy_rejection", END)
    return graph.compile()


# Compile once and reuse the graph for every invocation.
sovereign_agent = build_sovereign_agent()


def run_sovereign_agent_loop(
    initial_state: SovereignAgentState,
) -> SovereignAgentState:
    """Run the compiled LangGraph workflow with a fresh trace and correction count."""
    state = dict(initial_state)
    state["skills_trace"] = []
    state["policy_correction_count"] = 0
    state["policy_correction_applied"] = False
    state["policy_recalculation_pending"] = False
    return sovereign_agent.invoke(state)


if __name__ == "__main__":
    sample_state: SovereignAgentState = {
        "thread_id": "ds2-kasserine-2026-001",
        "node_code": "KAS-SBEITLA-PLOT-04",
        "darja_input": (
            "Ya khouya fi Kasserine el sonda habtet 28% "
            "wel skhana 37 darja, lazmenna maa urgent!"
        ),
        "moisture_pct": 28.4,
        "temp_c": 37.2,
        "flow_l_min": 182.0,
    }
    result = run_sovereign_agent_loop(sample_state)
    print(result["final_explanation"])
    print("Trace:", " -> ".join(result["skills_trace"]))
