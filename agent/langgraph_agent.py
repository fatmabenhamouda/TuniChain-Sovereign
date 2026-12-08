"""Stateful intake-to-contract LangGraph workflow for the TuniSovereign agent.

Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)
"""

import os
import sys
from typing import Any, Dict, List, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from dotenv import load_dotenv

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(REPOSITORY_ROOT, ".env"))
if REPOSITORY_ROOT not in sys.path:
    sys.path.insert(0, REPOSITORY_ROOT)

from agent.skills.tunisovereign_skills import (
    TelemetryAnomalySkill,
    ZKContractSettlementSkill,
)
from agent.llm_client import extract_darja_intent
from backend.tunisovereign_core.ml_anomaly import TunisianTelemetryAnomalyEngine
from contracts.web3_zk_client import (
    anchor_commitment_on_anvil,
    build_zk_salted_commitment,
)
from mcp_server.mcp_client import call_mcp_tool, read_mcp_resource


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
    mcp_context: Dict[str, Any]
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
    """Node 1: extract a Darja intent using Groq/Ollama with rule fallback."""
    intent = extract_darja_intent(state["darja_input"])
    trace_label = (
        "DarjaDialectParserSkill"
        if intent["llm_provider"] == "rule_based_fallback"
        else f"LLM::{intent['llm_provider']}::DarjaDialectParserSkill"
    )
    return {
        "parsed_intent": intent,
        "skills_trace": state.get("skills_trace", []) + [trace_label],
    }


def load_mcp_context(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 2: load quota policy context from an MCP resource."""
    governorate = state["parsed_intent"]["governorate"]
    policy = read_mcp_resource(
        f"tunisovereign://governorate/{governorate}/quota-policy"
    )
    return {
        "mcp_context": policy,
        "skills_trace": state.get("skills_trace", [])
        + ["MCP::governorate_quota_policy_resource"],
    }


def detect_telemetry_anomaly(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 3: combine the ML engine with the human-readable anomaly skill."""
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
    """Call MCP allocation tool using the policy context loaded earlier."""
    intent = state["parsed_intent"]
    policy_context = state["mcp_context"]
    allocation = call_mcp_tool(
        "calculate_sovereign_quota_allocation",
        {
            "governorate": intent["governorate"],
            "current_metric_value": state["moisture_pct"],
            "ambient_temp_c": state["temp_c"],
            "requested_units": intent["requested_units"],
        },
    )
    if allocation["max_daily_quota"] != policy_context["max_daily_quota"]:
        raise RuntimeError("MCP quota tool disagrees with the loaded quota resource")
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


def create_zk_commitment(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 5: generate a salted commitment and validate the quota witness."""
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
    commitment_hash = build_zk_salted_commitment(
        state["node_code"], approved_units, max_quota
    )
    receipt = {
        **skill_receipt,
        "skill": skill.skill_name,
        "zk_commitment_hash": commitment_hash,
        "public_inputs": {
            "governorate": intent["governorate"],
            "approved_units": approved_units,
            "max_quota": max_quota,
            "range_check_passed": approved_units <= max_quota,
        },
        "commitment_scheme": "salted-sha256",
    }
    return {
        "zk_receipt": receipt,
        "skills_trace": state.get("skills_trace", []) + [skill.skill_name],
    }


def execute_smart_contract(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 6: submit the salted commitment to TuniSovereignLedger."""
    allocation = state["mcp_allocation"]
    intent = state["parsed_intent"]
    previous_receipt = state["zk_receipt"]
    approved_units = allocation["recommended_units"]
    max_quota = allocation["max_daily_quota"]
    web3_receipt = anchor_commitment_on_anvil(
        node_code=state["node_code"],
        governorate=intent["governorate"],
        agent_thread_id=state["thread_id"],
        approved_units=approved_units,
        max_quota=max_quota,
        commitment_hash=previous_receipt["zk_commitment_hash"],
    )
    receipt = {
        **previous_receipt,
        **web3_receipt,
        "skill": previous_receipt["skill"],
        "commitment_scheme": "salted-sha256",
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
        + ["Web3.py::TuniSovereignLedger.anchorZKSettlement"],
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


def build_sovereign_agent(checkpointer=None):
    """Build the cyclic intake-to-contract workflow with optional checkpoints."""
    graph = StateGraph(SovereignAgentState)
    graph.add_node("darja_intake", parse_darja_request)
    graph.add_node("mcp_context", load_mcp_context)
    graph.add_node("telemetry_anomaly", detect_telemetry_anomaly)
    graph.add_node("mcp_allocation", calculate_mcp_allocation)
    graph.add_node("policy_gate", policy_self_correction_gate)
    graph.add_node("zk_prover", create_zk_commitment)
    graph.add_node("contract_execution", execute_smart_contract)
    graph.add_node("policy_rejection", reject_non_compliant_allocation)

    graph.add_edge(START, "darja_intake")
    graph.add_edge("darja_intake", "mcp_context")
    graph.add_edge("mcp_context", "telemetry_anomaly")
    graph.add_edge("telemetry_anomaly", "mcp_allocation")
    graph.add_edge("mcp_allocation", "policy_gate")
    graph.add_conditional_edges(
        "policy_gate",
        route_after_policy_gate,
        {
            "recalculate": "mcp_allocation",
            "settle": "zk_prover",
            "reject": "policy_rejection",
        },
    )
    graph.add_edge("zk_prover", "contract_execution")
    graph.add_edge("contract_execution", END)
    graph.add_edge("policy_rejection", END)
    return graph.compile(checkpointer=checkpointer)


# Compile once and reuse the graph for every invocation.
sovereign_agent = None
_postgres_checkpointer = None
_postgres_connection = None


def _get_agent():
    """Lazily create the optional PostgreSQL-backed LangGraph checkpointer."""
    global sovereign_agent, _postgres_checkpointer, _postgres_connection
    if sovereign_agent is not None:
        return sovereign_agent

    checkpointer = None
    database_uri = os.getenv("AGENT_CHECKPOINT_DB_URI", "").strip()
    if database_uri:
        import psycopg
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row

        _postgres_connection = psycopg.connect(
            database_uri,
            autocommit=True,
            prepare_threshold=0,
            row_factory=dict_row,
        )
        _postgres_checkpointer = PostgresSaver(_postgres_connection)
        _postgres_checkpointer.setup()
        checkpointer = _postgres_checkpointer

    sovereign_agent = build_sovereign_agent(checkpointer)
    return sovereign_agent


def run_sovereign_agent_loop(
    initial_state: SovereignAgentState,
) -> SovereignAgentState:
    """Run the compiled LangGraph workflow with a fresh trace and correction count."""
    state = dict(initial_state)
    state["skills_trace"] = []
    state["policy_correction_count"] = 0
    state["policy_correction_applied"] = False
    state["policy_recalculation_pending"] = False
    return _get_agent().invoke(
        state,
        config={"configurable": {"thread_id": state["thread_id"]}},
    )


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
