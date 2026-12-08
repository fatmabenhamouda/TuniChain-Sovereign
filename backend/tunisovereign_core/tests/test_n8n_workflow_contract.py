"""Contract tests for the dashboard-to-n8n boundary alert integration."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def _workflow():
    path = ROOT / "workflows" / "tunisovereign_n8n_boundary_workflow.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_boundary_webhook_contract_matches_dashboard_payload():
    workflow = _workflow()
    nodes = {node["name"]: node for node in workflow["nodes"]}
    dashboard = (ROOT / "dashboard" / "streamlit_command_center.py").read_text(
        encoding="utf-8"
    )

    webhook = nodes["Boundary Alert Webhook"]
    assert webhook["parameters"]["httpMethod"] == "POST"
    assert webhook["parameters"]["path"] == "tunisovereign-boundary-alert"

    # The dashboard posts these top-level keys to the webhook.
    for payload_key in (
        '"severity": severity',
        '"node_code": node_code',
        '"governorate":',
        '"anomaly":',
        '"final_explanation":',
        '"receipt": receipt',
    ):
        assert payload_key in dashboard

    critical = nodes["Critical Boundary?"]
    condition = critical["parameters"]["conditions"]["conditions"][0]
    assert condition["leftValue"] == "={{ $json.body.severity }}"
    assert condition["rightValue"] == "CRITICAL"

    critical_fields = nodes["Record Critical Alert"]["parameters"]["assignments"]["assignments"]
    normal_fields = nodes["Record Boundary Alert"]["parameters"]["assignments"]["assignments"]
    critical_expressions = {item["name"]: item["value"] for item in critical_fields}
    normal_expressions = {item["name"]: item["value"] for item in normal_fields}

    assert critical_expressions["severity"] == "={{ $json.body.severity }}"
    assert critical_expressions["node_code"] == "={{ $json.body.node_code }}"
    assert critical_expressions["agent_summary"] == "={{ $json.body.final_explanation }}"
    assert critical_expressions["receipt_tx_hash"] == "={{ $json.body.receipt.tx_hash }}"
    assert normal_expressions["severity"] == "={{ $json.body.severity }}"
    assert normal_expressions["node_code"] == "={{ $json.body.node_code }}"
    assert normal_expressions["agent_summary"] == "={{ $json.body.final_explanation }}"

    branches = workflow["connections"]["Critical Boundary?"]["main"]
    assert branches[0][0]["node"] == "Record Critical Alert"
    assert branches[1][0]["node"] == "Record Boundary Alert"


def test_n8n_workflow_is_deliberately_inactive_until_operator_setup():
    workflow = _workflow()
    assert workflow["active"] is False
    assert workflow["name"] == "TuniSovereign Boundary Alert Intake"


def test_n8n_port_is_bound_to_localhost_only():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert '"127.0.0.1:5678:5678"' in compose
