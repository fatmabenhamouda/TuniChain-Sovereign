"""Integration checks for Member 3 skills in the compiled LangGraph workflow.

MCP and Web3 are replaced with deterministic fakes. These tests validate the
workflow/skill contracts without requiring a live MCP server or Anvil node.

Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)
"""

import importlib
import sys
import types

import pytest
from langgraph.checkpoint.base import BaseCheckpointSaver


@pytest.fixture
def workflow_module(monkeypatch):
    monkeypatch.setenv("AGENT_CHECKPOINT_DB_URI", "")
    monkeypatch.setenv("AGENT_LLM_PROVIDER", "rule_based")
    contract_module = types.ModuleType("contracts.web3_zk_client")

    def fake_anchor_commitment_on_anvil(**kwargs):
        return {
            "zk_commitment_hash": "0x" + "a" * 64,
            "tx_hash": "0x" + "b" * 64,
            "block_number": 1024,
            "network": "Foundry-Anvil-Local (Mock)",
            "public_inputs": {
                "governorate": kwargs["governorate"],
                "approved_units": kwargs["approved_units"],
                "max_quota": kwargs["max_quota"],
                "range_proof_valid": kwargs["approved_units"] <= kwargs["max_quota"],
            },
        }

    contract_module.anchor_commitment_on_anvil = fake_anchor_commitment_on_anvil
    contract_module.build_zk_salted_commitment = (
        lambda node_code, approved_units, max_quota: "0x" + "c" * 64
    )

    mcp_module = types.ModuleType("mcp_server.mcp_client")

    def fake_call_mcp_tool(tool_name, arguments):
        if tool_name == "calculate_sovereign_quota_allocation":
            return {
                "governorate": arguments["governorate"],
                "recommended_units": min(arguments["requested_units"], 4200.0),
                "max_daily_quota": 4200.0,
            }
        if tool_name == "validate_sovereign_quota_compliance":
            return {
                "is_compliant": True,
                "status": "COMPLIANT",
                "max_daily_quota": 4200.0,
            }
        raise AssertionError(f"Unexpected MCP tool: {tool_name}")

    mcp_module.call_mcp_tool = fake_call_mcp_tool
    mcp_module.read_mcp_resource = lambda uri: {
        "max_daily_quota": 4200.0,
        "critical_threshold": 35.0,
        "priority_tier": "Priority-A",
    }

    monkeypatch.setitem(sys.modules, "contracts.web3_zk_client", contract_module)
    monkeypatch.setitem(sys.modules, "mcp_server.mcp_client", mcp_module)
    sys.modules.pop("agent.langgraph_agent", None)

    return importlib.import_module("agent.langgraph_agent")


def test_three_skills_run_through_compiled_langgraph_workflow(workflow_module):
    initial_state = {
        "thread_id": "member-3-integration-test",
        "node_code": "KAS-SBEITLA-PLOT-04",
        "darja_input": "Nheb naaref etat mta3 el ma fi Kasserine",
        "moisture_pct": 58.0,
        "temp_c": 27.0,
        "flow_l_min": 120.0,
    }

    result = workflow_module.run_sovereign_agent_loop(initial_state)

    assert result["parsed_intent"]["skill"] == "DarjaDialectParserSkill"
    assert result["anomaly_report"]["skill"] == "TelemetryAnomalySkill"
    assert result["anomaly_report"]["engine"] == "TunisianTelemetryAnomalyEngine"
    assert result["zk_receipt"]["skill"] == "ZKContractSettlementSkill"
    assert result["policy_report"]["is_compliant"] is True
    assert result["mcp_context"]["max_daily_quota"] == 4200.0
    assert "DarjaDialectParserSkill" in result["skills_trace"]
    assert "TelemetryAnomalySkill" in result["skills_trace"]
    assert "ZKContractSettlementSkill" in result["skills_trace"]
    assert result["zk_receipt"]["network"] == "Foundry-Anvil-Local (Mock)"


def test_langgraph_passes_reading_and_history_to_ml_engine(workflow_module, monkeypatch):
    calls = []

    class FakeAnomalyEngine:
        def analyze_reading(self, moisture, temperature, flow, history=None):
            calls.append((moisture, temperature, flow, history))
            return {
                "is_anomaly": True,
                "severity": "CRITICAL",
                "anomaly_confidence": 0.75,
                "isolation_forest": True,
                "rolling_z_score": False,
                "engine": "TunisianTelemetryAnomalyEngine",
                "forecast_next": {
                    "moisture_pct": 58.0,
                    "temp_c": 27.0,
                    "flow_l_min": 120.0,
                },
            }

    monkeypatch.setattr(
        workflow_module, "TunisianTelemetryAnomalyEngine", FakeAnomalyEngine
    )
    history = [
        {"moisture_pct": 58.0, "temp_c": 27.0, "flow_l_min": 120.0}
        for _ in range(23)
    ]
    result = workflow_module.run_sovereign_agent_loop(
        {
            "thread_id": "ml-integration-test",
            "node_code": "KAS-SBEITLA-PLOT-04",
            "darja_input": "Nheb naaref etat mta3 el ma fi Kasserine",
            "moisture_pct": 28.0,
            "temp_c": 37.0,
            "flow_l_min": 182.0,
            "telemetry_history": history,
        }
    )

    assert calls == [(28.0, 37.0, 182.0, history)]
    assert result["anomaly_report"]["engine"] == "TunisianTelemetryAnomalyEngine"
    assert result["anomaly_report"]["severity"] == "CRITICAL"
    assert result["anomaly_report"]["isolation_forest"] is True
    assert set(result["anomaly_report"]["forecast_next"]) == {
        "moisture_pct",
        "temp_c",
        "flow_l_min",
    }


def test_postgres_checkpointer_is_configured_lazily(workflow_module, monkeypatch):
    connection_calls = []
    setup_calls = []

    class FakeSaver(BaseCheckpointSaver):
        def __init__(self, connection):
            self.connection = connection

        def setup(self):
            setup_calls.append(True)

    postgres_module = types.ModuleType("langgraph.checkpoint.postgres")
    postgres_module.PostgresSaver = FakeSaver
    psycopg_module = types.ModuleType("psycopg")
    psycopg_module.connect = lambda *args, **kwargs: connection_calls.append(
        (args, kwargs)
    ) or object()
    psycopg_rows_module = types.ModuleType("psycopg.rows")
    psycopg_rows_module.dict_row = object()
    monkeypatch.setitem(sys.modules, "langgraph.checkpoint.postgres", postgres_module)
    monkeypatch.setitem(sys.modules, "psycopg", psycopg_module)
    monkeypatch.setitem(sys.modules, "psycopg.rows", psycopg_rows_module)
    monkeypatch.setenv(
        "AGENT_CHECKPOINT_DB_URI", "postgresql://agent:secret@db:5432/agent"
    )
    monkeypatch.setattr(workflow_module, "sovereign_agent", None)
    monkeypatch.setattr(workflow_module, "_postgres_checkpointer", None)
    monkeypatch.setattr(workflow_module, "_postgres_connection", None)

    workflow_module._get_agent()

    assert setup_calls == [True]
    assert connection_calls[0][1]["autocommit"] is True
    assert connection_calls[0][1]["row_factory"] is psycopg_rows_module.dict_row
    assert workflow_module._postgres_checkpointer.connection is workflow_module._postgres_connection


def test_langgraph_rejects_allocation_after_one_policy_correction(
    workflow_module, monkeypatch
):
    validation_calls = 0

    def always_reject_policy(tool_name, arguments):
        nonlocal validation_calls
        if tool_name == "calculate_sovereign_quota_allocation":
            return {
                "governorate": arguments["governorate"],
                "recommended_units": arguments["requested_units"],
                "max_daily_quota": 1000.0,
            }
        if tool_name == "validate_sovereign_quota_compliance":
            validation_calls += 1
            return {
                "is_compliant": False,
                "status": "OVER_QUOTA",
                "max_daily_quota": 1000.0,
            }
        raise AssertionError(f"Unexpected MCP tool: {tool_name}")

    monkeypatch.setattr(workflow_module, "call_mcp_tool", always_reject_policy)
    monkeypatch.setattr(
        workflow_module,
        "read_mcp_resource",
        lambda uri: {"max_daily_quota": 1000.0},
    )
    initial_state = {
        "thread_id": "member-3-rejection-test",
        "node_code": "KAS-SBEITLA-PLOT-04",
        "darja_input": "Nheb naaref etat mta3 el ma fi Kasserine",
        "moisture_pct": 58.0,
        "temp_c": 27.0,
        "flow_l_min": 120.0,
    }

    result = workflow_module.run_sovereign_agent_loop(initial_state)

    assert validation_calls == 2
    assert result["policy_correction_count"] == 1
    assert result["policy_correction_applied"] is True
    assert result["zk_receipt"] == {}
    assert "Settlement rejected" in result["final_explanation"]
    assert "PolicyGate::REJECT" in result["skills_trace"]
