import sys
import os
from datetime import datetime, timezone
from pathlib import Path

import grpc
from django.test import TestCase

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPOSITORY_ROOT / "grpc_service"))

import tunisovereign_pb2 as pb2
from server import TelemetryIngestServicer
from tunisovereign_core.models import CooperativeUnit, ResourceNodePlot, StakeholderUser, TelemetryReading


class _Abort(Exception):
    def __init__(self, status, details):
        self.status = status
        self.details = details


class _Context:
    def abort(self, status, details):
        raise _Abort(status, details)


class GrpcTelemetryIngestionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        os.environ["TELEMETRY_HMAC_SECRET"] = "grpc-test-secret"

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("TELEMETRY_HMAC_SECRET", None)
        super().tearDownClass()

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
        if "signature_hmac" not in overrides:
            fields["signature_hmac"] = self.servicer.packet_signature(
                pb2.TelemetryPacket(**fields), "grpc-test-secret"
            )
        return pb2.TelemetryPacket(**fields)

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

    def test_invalid_signature_is_rejected(self):
        with self.assertRaises(_Abort) as raised:
            self.servicer.StreamTelemetry(
                iter([self.make_packet(signature_hmac="forged")]), _Context()
            )
        self.assertEqual(raised.exception.status, grpc.StatusCode.UNAUTHENTICATED)
        self.assertEqual(TelemetryReading.objects.count(), 0)
