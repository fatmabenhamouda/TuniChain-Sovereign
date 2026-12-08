import sys
import unittest
from pathlib import Path

import numpy as np

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPOSITORY_ROOT))

from agent.skills.tunisovereign_skills import (
    DarjaDialectParserSkill,
    TelemetryAnomalySkill,
    ZKContractSettlementSkill,
)
from backend.tunisovereign_core.ml_anomaly import TunisianTelemetryAnomalyEngine
from mcp_server.tunisovereign_mcp import (
    calculate_sovereign_quota_allocation,
    get_governorate_quota_policy,
)


class RollingZScoreTests(unittest.TestCase):
    def test_flags_outlier_against_prior_window(self):
        values = np.array([10.0] * 8 + [50.0])

        flags = TunisianTelemetryAnomalyEngine.rolling_z_score_flags(
            values,
            window=8,
            min_periods=8,
        )

        self.assertFalse(flags[:8].any())
        self.assertTrue(flags[8])

    def test_benchmark_reports_metrics_for_both_detectors_and_combination(self):
        metrics = TunisianTelemetryAnomalyEngine().fit_and_evaluate_synthetic_benchmark()

        self.assertEqual(metrics["samples"], 500)
        self.assertEqual(metrics["injected_anomalies"], 40)
        for detector in ("isolation_forest", "rolling_z_score", "combined"):
            self.assertIn("precision", metrics[detector])
            self.assertIn("recall", metrics[detector])
            self.assertIn("f1_score", metrics[detector])
        self.assertEqual(metrics["f1_score"], metrics["combined"]["f1_score"])


class ModularSkillTests(unittest.TestCase):
    def test_darja_skill_parses_urgent_governorate_request(self):
        result = DarjaDialectParserSkill().execute(
            "Urgent, habtet el sondage fi Sidi Bouzid"
        )

        self.assertEqual(result["governorate"], "Sidi_Bouzid")
        self.assertEqual(result["intent_type"], "URGENT_QUOTA_AND_ANOMALY_CHECK")
        self.assertEqual(result["requested_units"], 3200.0)

    def test_telemetry_skill_classifies_normal_and_critical_readings(self):
        skill = TelemetryAnomalySkill()

        normal = skill.execute(moisture_pct=55.0, temp_c=25.0, flow_l_min=100.0)
        critical = skill.execute(moisture_pct=28.0, temp_c=37.0, flow_l_min=195.0)

        self.assertFalse(normal["is_anomaly"])
        self.assertEqual(normal["severity"], "LOW")
        self.assertTrue(critical["is_anomaly"])
        self.assertEqual(critical["severity"], "CRITICAL")

    def test_telemetry_skill_flags_track_one_two_hour_moisture_drop(self):
        report = TelemetryAnomalySkill().execute(
            moisture_pct=40.0,
            temp_c=28.0,
            flow_l_min=10.0,
            telemetry_history=[
                {"timestamp": "2026-12-08T10:00:00+00:00", "moisture_pct": 55.0},
                {"timestamp": "2026-12-08T12:00:00+00:00", "moisture_pct": 40.0},
            ],
        )
        self.assertTrue(report["is_anomaly"])
        self.assertEqual(report["severity"], "CRITICAL")

    def test_zk_skill_creates_repeatable_receipt_and_enforces_quota(self):
        skill = ZKContractSettlementSkill()
        kwargs = {
            "node_code": "NODE-001",
            "governorate": "Kasserine",
            "approved_units": 100.0,
            "max_quota": 200.0,
            "thread_id": "test-thread",
        }

        first = skill.execute(**kwargs)
        second = skill.execute(**kwargs)
        self.assertEqual(first["zk_commitment_hash"], second["zk_commitment_hash"])
        self.assertTrue(first["public_inputs"]["quota_compliance_verified"])

        with self.assertRaises(ValueError):
            skill.execute(**{**kwargs, "approved_units": 201.0})


class FastMCPDomainTests(unittest.TestCase):
    def test_governorate_policy_resource_returns_expected_policy(self):
        policy = get_governorate_quota_policy("Gafsa")

        self.assertEqual(policy["max_daily_quota"], 3800.0)
        self.assertEqual(policy["critical_threshold"], 36.0)

    def test_quota_tool_never_exceeds_policy_limit(self):
        allocation = calculate_sovereign_quota_allocation(
            governorate="Kasserine",
            current_metric_value=10.0,
            ambient_temp_c=45.0,
            requested_units=5000.0,
        )

        self.assertLessEqual(allocation["recommended_units"], allocation["max_daily_quota"])
        self.assertTrue(allocation["within_quota"])
