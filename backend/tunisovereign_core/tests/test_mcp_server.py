"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

import sys
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPOSITORY_ROOT))

from mcp_server.tunisovereign_mcp import (
    calculate_sovereign_quota_allocation,
    get_governorate_quota_policy,
    get_governorates_directory,
    validate_sovereign_quota_compliance,
)


class FastMCPResourceTests(unittest.TestCase):
    def test_governorate_policy_returns_expected_values(self):
        policy = get_governorate_quota_policy("Gafsa")
        self.assertEqual(policy["max_daily_quota"], 3800.0)
        self.assertEqual(policy["critical_threshold"], 36.0)

    def test_governorates_directory_lists_all_configured_governorates(self):
        directory = get_governorates_directory()
        self.assertEqual(directory["count"], 6)
        self.assertEqual(directory["count"], len(directory["governorates"]))
        self.assertIn("Kasserine", [item["name"] for item in directory["governorates"]])


class FastMCPToolTests(unittest.TestCase):
    def test_allocation_tool_never_exceeds_daily_limit(self):
        result = calculate_sovereign_quota_allocation(
            governorate="Kasserine",
            current_metric_value=10.0,
            ambient_temp_c=45.0,
            requested_units=5000.0,
        )
        self.assertLessEqual(result["recommended_units"], result["max_daily_quota"])
        self.assertTrue(result["within_quota"])

    def test_compliance_tool_accepts_allocation_within_limit(self):
        result = validate_sovereign_quota_compliance("Gafsa", 3000.0)
        self.assertTrue(result["is_compliant"])
        self.assertEqual(result["status"], "COMPLIANT")
        self.assertEqual(result["excess_units"], 0.0)

    def test_compliance_tool_rejects_allocation_over_limit(self):
        result = validate_sovereign_quota_compliance("Gafsa", 4000.0)
        self.assertFalse(result["is_compliant"])
        self.assertEqual(result["status"], "NON_COMPLIANT")
        self.assertEqual(result["excess_units"], 200.0)

    def test_compliance_tool_rejects_negative_allocation(self):
        with self.assertRaises(ValueError):
            validate_sovereign_quota_compliance("Gafsa", -1.0)


if __name__ == "__main__":
    unittest.main()
