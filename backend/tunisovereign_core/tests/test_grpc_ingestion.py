"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

import hashlib
import hmac
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import grpc
from django.test import TestCase

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(REPOSITORY_ROOT / "grpc_service"))

import tunisovereign_pb2 as pb2
from server import TelemetryIngestServicer
from tunisovereign_core.models import CooperativeUnit, ResourceNodePlot, StakeholderUser, TelemetryReading
from simulator.tunisian_simulator import generate_telemetry_batch


class _Abort(Exception):
    def __init__(self, status, details):
        self.status = status
        self.details = details


class _Context:
    def __init__(self, metadata=()):
        self._metadata = tuple(
            SimpleNamespace(key=key, value=value) for key, value in metadata
        )

    def invocation_metadata(self):
        return self._metadata

    def abort(self, status, details):
        raise _Abort(status, details)


class GrpcTelemetryIngestionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        owner = StakeholderUser.objects.create_user(
            username="grpc-test-owner",
            password="test-password",
            governorate="Kasserine",
        )
        cooperative = CooperativeUnit.objects.create(
            name="gRPC Test Cooperative",
            governorate="Kasserine",
            daily_quota_limit=1000,
        )
        cls.node = ResourceNodePlot.objects.create(
            coop=cooperative,
            owner=owner,
            node_code="GRPC-TEST-NODE",
            crop_or_sector_type="Test plot",
        )
        cls.servicer = TelemetryIngestServicer()

    def setUp(self):
        self.env_patcher = patch.dict(
            os.environ,
            {
                "TELEMETRY_HMAC_SECRET": "grpc-test-secret",
                "GRPC_AUDIT_API_TOKEN": "ci-grpc-audit-token",
            },
        )
        self.env_patcher.start()
        self.addCleanup(self.env_patcher.stop)

    def make_packet(self, **overrides):
        fields = {
            "node_code": self.node.node_code,
            "governorate": "Kasserine",
            "metric_type": "MOISTURE",
            "value": 45.0,
            "iso_timestamp": datetime.now(timezone.utc).isoformat(),
            "signature_hmac": "",
        }
        fields.update(overrides)
        payload = (
            f"{fields['node_code']}|{fields['governorate']}|{fields['metric_type']}|"
            f"{format(fields['value'], '.12g')}|{fields['iso_timestamp']}"
        )
        if not fields["signature_hmac"]:
            fields["signature_hmac"] = hmac.new(
                b"grpc-test-secret",
                payload.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
        return pb2.TelemetryPacket(**fields)

    def test_simulator_signature_matches_server_canonicalization(self):
        generated = generate_telemetry_batch(hours=1, secret_key="grpc-test-secret")
        sample = generated[0]
        packet = pb2.TelemetryPacket(
            node_code=sample["node_code"],
            governorate=sample["governorate"],
            metric_type=sample["metric_type"],
            value=sample["moisture_pct"],
            iso_timestamp=sample["iso_timestamp"],
            signature_hmac=sample["signature_hmac"],
        )

        self.assertEqual(
            self.servicer.packet_signature(packet, "grpc-test-secret"),
            sample["signature_hmac"],
        )

    def test_valid_packet_is_persisted(self):
        ack = self.servicer.StreamTelemetry(
            iter([self.make_packet()]),
            _Context(),
        )

        self.assertEqual(ack.accepted_count, 1)
        reading = TelemetryReading.objects.get(node=self.node)
        self.assertEqual(reading.metric_type, TelemetryReading.MetricType.SOIL_MOISTURE)
        self.assertEqual(reading.value, 45.0)
        self.assertEqual(reading.ingestion_protocol, "gRPC")


    @patch("server.run_sovereign_agent_loop", return_value={})
    def test_low_moisture_packet_triggers_agent_loop(self, run_agent):
        ack = self.servicer.StreamTelemetry(
            iter([self.make_packet(value=30.1)]),
            _Context(),
        )

        self.assertEqual(ack.accepted_count, 1)
        self.assertTrue(ack.anomaly_triggered)
        self.assertEqual(
            ack.agent_thread_id,
            f"grpc-auto-{self.node.node_code}-1",
        )
        run_agent.assert_called_once()

    @patch(
        "server.run_sovereign_agent_loop",
        return_value={"zk_receipt": {"tx_hash": "0x" + "a" * 64}},
    )
    def test_urgent_audit_returns_agent_receipt(self, run_agent):
        response = self.servicer.TriggerUrgentAudit(
            pb2.AuditRequest(
                node_code=self.node.node_code,
                reason="Suspicion de fuite",
            ),
            _Context((("authorization", "Bearer ci-grpc-audit-token"),)),
        )

        self.assertEqual(response.status, "VERIFIED_AND_ANCHORED")
        self.assertEqual(response.tx_hash, "0x" + "a" * 64)
        run_agent.assert_called_once()



    def test_invalid_hmac_signature_is_rejected(self):
        packet = self.make_packet(signature_hmac="invalid-signature")
        with self.assertRaises(_Abort) as raised:
            self.servicer.StreamTelemetry(iter([packet]), _Context())

        self.assertEqual(raised.exception.status, grpc.StatusCode.UNAUTHENTICATED)
        self.assertEqual(TelemetryReading.objects.count(), 0)

    def test_missing_hmac_configuration_fails_closed(self):
        with patch.dict(os.environ, {"TELEMETRY_HMAC_SECRET": ""}):
            with self.assertRaises(_Abort) as raised:
                self.servicer.StreamTelemetry(
                    iter([self.make_packet()]),
                    _Context(),
                )

        self.assertEqual(
            raised.exception.status,
            grpc.StatusCode.FAILED_PRECONDITION,
        )
        self.assertEqual(TelemetryReading.objects.count(), 0)

    def test_urgent_audit_rejects_missing_bearer_token(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.TriggerUrgentAudit(
                pb2.AuditRequest(
                    node_code=self.node.node_code,
                    reason="Suspicion de fuite",
                ),
                _Context(),
            )

        self.assertEqual(
            raised.exception.status,
            grpc.StatusCode.UNAUTHENTICATED,
        )

    @patch(
        "server.run_sovereign_agent_loop",
        return_value={"zk_receipt": {"tx_hash": "0x" + "b" * 64}},
    )
    def test_urgent_audit_accepts_case_insensitive_bearer_scheme(self, run_agent):
        response = self.servicer.TriggerUrgentAudit(
            pb2.AuditRequest(
                node_code=self.node.node_code,
                reason="Controle de fuite",
            ),
            _Context((("authorization", "bearer ci-grpc-audit-token"),)),
        )

        self.assertEqual(response.tx_hash, "0x" + "b" * 64)
        run_agent.assert_called_once()

    def test_urgent_audit_rejects_token_without_bearer_scheme(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.TriggerUrgentAudit(
                pb2.AuditRequest(
                    node_code=self.node.node_code,
                    reason="Suspicion de fuite",
                ),
                _Context((("authorization", "ci-grpc-audit-token"),)),
            )

        self.assertEqual(
            raised.exception.status,
            grpc.StatusCode.UNAUTHENTICATED,
        )

    def test_urgent_audit_rejects_unknown_node(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.TriggerUrgentAudit(
                pb2.AuditRequest(
                    node_code="UNKNOWN-NODE",
                    reason="Suspicion de fuite",
                ),
                _Context((("authorization", "Bearer ci-grpc-audit-token"),)),
            )

        self.assertEqual(raised.exception.status, grpc.StatusCode.NOT_FOUND)



    def test_non_finite_telemetry_value_is_rejected(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.StreamTelemetry(
                iter([self.make_packet(value=float("nan"))]),
                _Context(),
            )

        self.assertEqual(
            raised.exception.status,
            grpc.StatusCode.INVALID_ARGUMENT,
        )
        self.assertEqual(TelemetryReading.objects.count(), 0)

    def test_moisture_above_one_hundred_is_rejected(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.StreamTelemetry(
                iter([self.make_packet(value=100.1)]),
                _Context(),
            )

        self.assertEqual(
            raised.exception.status,
            grpc.StatusCode.INVALID_ARGUMENT,
        )
        self.assertEqual(TelemetryReading.objects.count(), 0)

    def test_packet_governorate_must_match_registered_node(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.StreamTelemetry(
                iter([self.make_packet(governorate="Gafsa")]),
                _Context(),
            )

        self.assertEqual(
            raised.exception.status,
            grpc.StatusCode.PERMISSION_DENIED,
        )
        self.assertEqual(TelemetryReading.objects.count(), 0)


    def test_unknown_node_is_rejected(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.StreamTelemetry(
                iter([self.make_packet(node_code="UNKNOWN-NODE")]),
                _Context(),
            )

        self.assertEqual(raised.exception.status, grpc.StatusCode.NOT_FOUND)
        self.assertEqual(TelemetryReading.objects.count(), 0)

    def test_unsupported_metric_is_rejected(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.StreamTelemetry(
                iter([self.make_packet(metric_type="UNKNOWN")]),
                _Context(),
            )

        self.assertEqual(raised.exception.status, grpc.StatusCode.INVALID_ARGUMENT)
        self.assertEqual(TelemetryReading.objects.count(), 0)

    def test_invalid_timestamp_is_rejected(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.StreamTelemetry(
                iter([self.make_packet(iso_timestamp="not-a-timestamp")]),
                _Context(),
            )

        self.assertEqual(raised.exception.status, grpc.StatusCode.INVALID_ARGUMENT)
        self.assertEqual(TelemetryReading.objects.count(), 0)
