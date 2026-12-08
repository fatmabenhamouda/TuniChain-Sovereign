"""Run the repository's reproducible telemetry anomaly evaluations.

From the repository root:
    python scripts/run_ml_evaluation.py
"""
from __future__ import annotations

import json
from pathlib import Path

from backend.tunisovereign_core.ml_anomaly import (
    TunisianTelemetryAnomalyEngine,
)


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    csv_path = (
        project_root
        / "simulator"
        / "output"
        / "simulated_telemetry.csv"
    )

    if not csv_path.is_file():
        raise FileNotFoundError(
            f"Telemetry dataset not found: {csv_path}"
        )

    synthetic_results = (
        TunisianTelemetryAnomalyEngine()
        .fit_and_evaluate_synthetic_benchmark()
    )
    csv_results = (
        TunisianTelemetryAnomalyEngine()
        .fit_and_evaluate_csv(csv_path)
    )

    print("=== Synthetic benchmark ===")
    print(json.dumps(synthetic_results, indent=2, ensure_ascii=False))
    print("\n=== Repository telemetry CSV ===")
    print(json.dumps(csv_results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
