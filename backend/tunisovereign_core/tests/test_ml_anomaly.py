"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

import unittest
from pathlib import Path

import numpy as np

from backend.tunisovereign_core.ml_anomaly import (
    TunisianTelemetryAnomalyEngine,
)


class ForecastTests(unittest.TestCase):
    def test_forecast_returns_mean_of_latest_values(self):
        result = TunisianTelemetryAnomalyEngine.forecast_next_value(
            [1, 2, 3, 4],
            window=3,
        )

        self.assertEqual(result, 3.0)

    def test_forecast_rejects_insufficient_values(self):
        with self.assertRaises(ValueError):
            TunisianTelemetryAnomalyEngine.forecast_next_value(
                [1, 2],
                window=3,
            )

    def test_forecast_rejects_non_finite_values(self):
        with self.assertRaises(ValueError):
            TunisianTelemetryAnomalyEngine.forecast_next_value(
                [1, np.nan, 3],
                window=3,
            )


class RollingZScoreTests(unittest.TestCase):
    def test_rolling_z_score_flags_outlier(self):
        values = [0] * 8 + [10]

        flags = TunisianTelemetryAnomalyEngine.rolling_z_score_flags(
            values,
            window=8,
            min_periods=8,
        )

        self.assertTrue(flags[-1])


class ReadingInferenceTests(unittest.TestCase):
    def test_analyze_reading_combines_isolation_forest_and_node_history(self):
        engine = TunisianTelemetryAnomalyEngine()
        history = [
            {"moisture_pct": 58.0, "temp_c": 27.0, "flow_l_min": 120.0}
            for _ in range(8)
        ]

        result = engine.analyze_reading(
            20.0, 27.0, 120.0, history=history
        )

        self.assertEqual(result["engine"], "TunisianTelemetryAnomalyEngine")
        self.assertTrue(result["isolation_forest"])
        self.assertTrue(result["rolling_z_score"])
        self.assertTrue(result["is_anomaly"])
        self.assertEqual(result["severity"], "CRITICAL")

    def test_analyze_reading_rejects_non_finite_values(self):
        with self.assertRaises(ValueError):
            TunisianTelemetryAnomalyEngine().analyze_reading(
                float("nan"), 27.0, 120.0
            )

    def test_analyze_reading_forecasts_features_after_full_window(self):
        history = [
            {"moisture_pct": 58.0, "temp_c": 27.0, "flow_l_min": 120.0}
            for _ in range(23)
        ]

        result = TunisianTelemetryAnomalyEngine().analyze_reading(
            58.0, 27.0, 120.0, history=history
        )

        self.assertEqual(
            set(result["forecast_next"]),
            {"moisture_pct", "temp_c", "flow_l_min"},
        )


class SyntheticBenchmarkTests(unittest.TestCase):
    def test_benchmark_reports_detection_metrics(self):
        engine = TunisianTelemetryAnomalyEngine()
        result = engine.fit_and_evaluate_synthetic_benchmark(
            n_samples=100,
        )

        self.assertEqual(result["samples"], 100)
        self.assertEqual(result["injected_anomalies"], 40)

        for detector in (
            "isolation_forest",
            "rolling_z_score",
            "combined",
        ):
            self.assertIn("precision", result[detector])
            self.assertIn("recall", result[detector])
            self.assertIn("f1_score", result[detector])


class CsvBenchmarkTests(unittest.TestCase):
    def test_csv_benchmark_reports_detection_metrics(self):
        csv_path = (
            Path(__file__).resolve().parents[3]
            / "simulator"
            / "output"
            / "simulated_telemetry.csv"
        )

        engine = TunisianTelemetryAnomalyEngine()
        result = engine.fit_and_evaluate_csv(csv_path)

        self.assertEqual(result["samples"], 432)
        self.assertEqual(result["true_anomalies"], 30)

        for metric in ("precision", "recall", "f1_score"):
            self.assertIn(metric, result)

        for detector in (
            "isolation_forest",
            "rolling_z_score",
            "combined",
        ):
            self.assertIn(detector, result)

            for metric in ("precision", "recall", "f1_score"):
                self.assertIn(metric, result[detector])


if __name__ == "__main__":
    unittest.main()
