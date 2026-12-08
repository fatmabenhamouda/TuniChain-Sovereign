import hashlib
import math
import re
from dataclasses import dataclass


@dataclass
class DarjaDialectParserSkill:
    """Parse Tunisian Darja / Arabizi / French requests into a structured intent."""

    skill_name: str = "DarjaDialectParserSkill"

    def execute(self, raw_darja_text: str, default_gov: str = "Kasserine") -> dict:
        if not isinstance(raw_darja_text, str):
            raise TypeError("raw_darja_text must be a string")
        if not isinstance(default_gov, str) or not default_gov.strip():
            raise ValueError("default_gov must be a non-empty string")

        text_lower = raw_darja_text.casefold()
        urgent_keywords = (
            "atchan", "habtet", "fuit", "aks", "urgent", "chah", "maach"
        )
        urgent = any(
            re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text_lower)
            for word in urgent_keywords
        )

        governorate = default_gov.strip()
        supported_governorates = (
            "kasserine", "sidi bouzid", "gafsa", "kairouan",
            "tozeur", "sfax", "beja",
        )
        for name in supported_governorates:
            if re.search(rf"(?<![a-z]){re.escape(name)}(?![a-z])", text_lower):
                governorate = name.title().replace(" ", "_")
                break

        return {
            "skill": self.skill_name,
            "detected_dialect": "ar-TN (Tunisian Darja)",
            "governorate": governorate,
            "intent_type": (
                "URGENT_QUOTA_AND_ANOMALY_CHECK"
                if urgent else "ROUTINE_STATUS_QUERY"
            ),
            "requested_units": 3200.0 if urgent else 1800.0,
            "raw_excerpt": raw_darja_text[:120],
        }


@dataclass
class TelemetryAnomalySkill:
    """Apply the project's initial rule-based telemetry anomaly checks."""

    skill_name: str = "TelemetryAnomalySkill"

    def execute(
        self, moisture_pct: float, temp_c: float, flow_l_min: float,
        telemetry_history=None,
    ) -> dict:
        values = {
            "moisture_pct": moisture_pct,
            "temp_c": temp_c,
            "flow_l_min": flow_l_min,
        }
        for name, value in values.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be a number")
            if not math.isfinite(value):
                raise ValueError(f"{name} must be finite")

        if not 0.0 <= moisture_pct <= 100.0:
            raise ValueError("moisture_pct must be between 0 and 100")
        if flow_l_min < 0.0:
            raise ValueError("flow_l_min must be non-negative")

        moisture_drop = 0.0
        if telemetry_history:
            # History is chronological; compare current moisture to the oldest
            # available complete reading within the two-hour evaluation window.
            from datetime import datetime, timedelta

            parsed = []
            for row in telemetry_history:
                stamp = row.get("timestamp")
                try:
                    stamp = datetime.fromisoformat(stamp) if isinstance(stamp, str) else stamp
                    if stamp is not None:
                        parsed.append((stamp, float(row["moisture_pct"])))
                except (TypeError, ValueError, KeyError):
                    continue
            if parsed:
                latest_time = max(item[0] for item in parsed)
                earliest = [value for stamp, value in parsed
                            if latest_time - timedelta(hours=2) <= stamp <= latest_time]
                if earliest:
                    moisture_drop = max(0.0, earliest[0] - moisture_pct)

        rapid_moisture_drop = moisture_drop > 12.0
        combined_heat_stress = moisture_pct < 33.0 and temp_c > 35.0
        low_moisture = moisture_pct < 35.0
        high_temperature = temp_c > 35.0
        high_flow = flow_l_min > 175.0
        is_anomaly = low_moisture or high_temperature or high_flow or rapid_moisture_drop

        critical = (moisture_pct < 30.0 or flow_l_min > 190.0
                    or rapid_moisture_drop or combined_heat_stress)
        severity = (
            "CRITICAL" if critical
            else "MEDIUM" if is_anomaly
            else "LOW"
        )

        # Heuristic severity signal, not a calibrated probability.
        moisture_signal = max(0.0, (35.0 - moisture_pct) / 35.0)
        temperature_signal = max(0.0, (temp_c - 35.0) / 25.0)
        flow_signal = max(0.0, (flow_l_min - 175.0) / 50.0)
        raw_signal = max(
            moisture_signal, temperature_signal, flow_signal
        )
        score = round(
            min(0.99, 0.05 + raw_signal) if is_anomaly else 0.05,
            3,
        )

        causes = []
        if low_moisture:
            causes.append("low soil moisture")
        if high_temperature:
            causes.append("high temperature")
        if high_flow:
            causes.append("abnormally high water flow")
        if rapid_moisture_drop:
            causes.append(f"rapid soil moisture drop ({moisture_drop:.1f} points in 2h)")
        if combined_heat_stress:
            causes.append("combined low soil moisture and heat stress")

        diagnosis = (
            "Detected: " + ", ".join(causes)
            if causes else "Normal operating envelope"
        )

        return {
            "skill": self.skill_name,
            "is_anomaly": is_anomaly,
            "severity": severity,
            "anomaly_confidence": score,
            "diagnosis": diagnosis,
        }


@dataclass
class ZKContractSettlementSkill:
    """Create a deterministic salted SHA-256 quota commitment for the workflow."""

    skill_name: str = "ZKContractSettlementSkill"

    def execute(
        self,
        node_code: str,
        governorate: str,
        approved_units: float,
        max_quota: float,
        thread_id: str,
    ) -> dict:
        for name, value in (
            ("approved_units", approved_units),
            ("max_quota", max_quota),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be a number")
            if not math.isfinite(value):
                raise ValueError(f"{name} must be finite")

        if not isinstance(node_code, str) or not node_code.strip():
            raise ValueError("node_code must be a non-empty string")
        if not isinstance(governorate, str) or not governorate.strip():
            raise ValueError("governorate must be a non-empty string")
        if not isinstance(thread_id, str) or not thread_id.strip():
            raise ValueError("thread_id must be a non-empty string")
        if approved_units < 0:
            raise ValueError("approved_units must be non-negative")
        if max_quota <= 0:
            raise ValueError("max_quota must be greater than zero")
        if approved_units > max_quota:
            raise ValueError(
                "Cannot create a compliant commitment when "
                "approved_units exceeds max_quota"
            )

        # Project simulation salt: this is a commitment hash, not a ZK proof.
        private_witness = (
            f"{node_code}|{approved_units:.2f}|{max_quota:.2f}"
            "|tunisovereign-zk-salt-2026"
        )
        commitment_hash = (
            "0x" + hashlib.sha256(private_witness.encode("utf-8")).hexdigest()
        )
        tx_payload = f"{commitment_hash}|{governorate}|{thread_id}"
        simulated_tx_hash = (
            "0x" + hashlib.sha256(tx_payload.encode("utf-8")).hexdigest()
        )

        return {
            "skill": self.skill_name,
            "zk_commitment_hash": commitment_hash,
            "tx_hash": simulated_tx_hash,
            "block_number": 1024,
            "network": "Foundry-Anvil-Local (ChainID 31337)",
            "public_inputs": {
                "governorate": governorate,
                "approved_units": approved_units,
                "max_quota": max_quota,
                "quota_compliance_verified": True,
            },
        }
