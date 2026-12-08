"""Structural checks for the exported n8n boundary workflow."""
import json
from pathlib import Path
import unittest


WORKFLOW_PATH = (
    Path(__file__).resolve().parent / "tunisovereign_n8n_boundary_workflow.json"
)


class BoundaryWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}

    def test_workflow_has_connected_webhook_gate_and_two_responses(self):
        self.assertIn("Receive_Django_Boundary_Event", self.nodes)
        self.assertIn("Is_Critical_Severity", self.nodes)
        self.assertIn("Acknowledge_Critical_Event", self.nodes)
        self.assertIn("Acknowledge_NonCritical_Event", self.nodes)

        connections = self.workflow["connections"]
        self.assertEqual(
            connections["Receive_Django_Boundary_Event"]["main"][0][0]["node"],
            "Is_Critical_Severity",
        )
        branches = connections["Is_Critical_Severity"]["main"]
        self.assertEqual(branches[0][0]["node"], "Acknowledge_Critical_Event")
        self.assertEqual(branches[1][0]["node"], "Acknowledge_NonCritical_Event")

    def test_critical_gate_and_webhook_response_mode(self):
        webhook = self.nodes["Receive_Django_Boundary_Event"]
        self.assertEqual(webhook["parameters"]["responseMode"], "responseNode")
        gate = self.nodes["Is_Critical_Severity"]
        condition = gate["parameters"]["conditions"]["conditions"][0]
        self.assertEqual(condition["leftValue"], "={{ $json.body.severity }}")
        self.assertEqual(condition["rightValue"], "CRITICAL")

    def test_no_placeholder_noop_nodes(self):
        self.assertFalse(
            any(node["type"] == "n8n-nodes-base.noOp" for node in self.nodes.values())
        )


if __name__ == "__main__":
    unittest.main()
