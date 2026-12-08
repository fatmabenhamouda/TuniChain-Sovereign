"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

import hashlib
import hmac
import math
import os
import sys
from concurrent import futures
from pathlib import Path

import grpc
import django
from django.utils import timezone
from django.utils.dateparse import parse_datetime

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = REPOSITORY_ROOT / "backend"
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tunisovereign_config.settings")
django.setup()

import tunisovereign_pb2 as pb2
import tunisovereign_pb2_grpc as pb2_grpc

from agent.langgraph_agent import run_sovereign_agent_loop
from tunisovereign_core.models import ResourceNodePlot, TelemetryReading


class TelemetryIngestServicer(pb2_grpc.TelemetryIngestServiceServicer):

    @staticmethod
    def _metadata_value(context, key):
        for item in context.invocation_metadata() or ():
            if item.key.lower() == key.lower():
                return item.value
        return None

    @staticmethod
    def _packet_signature(packet, secret):
        payload = (
            f"{packet.node_code}|{packet.governorate}|{packet.metric_type}|"
            f"{packet.value:.2f}|{packet.iso_timestamp}"
        )
        return hmac.new(
            secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _require_audit_token(self, context):
        expected = os.environ.get("GRPC_AUDIT_API_TOKEN", "")
        authorization = self._metadata_value(context, "authorization") or ""
        parts = authorization.split(None, 1)
        has_bearer_scheme = len(parts) == 2 and parts[0].casefold() == "bearer"
        supplied = parts[1].strip() if has_bearer_scheme else ""
        if not expected or not has_bearer_scheme or not supplied or not hmac.compare_digest(supplied, expected):
            context.abort(
                grpc.StatusCode.UNAUTHENTICATED,
                "A valid gRPC audit bearer token is required",
            )

    def StreamTelemetry(self, request_iterator, context):
        accepted = 0
        anomaly_triggered = False
        thread_id = ""

        secret = os.environ.get("GRPC_INGESTION_HMAC_SECRET", "")
        if not secret:
            context.abort(
                grpc.StatusCode.FAILED_PRECONDITION,
                "GRPC_INGESTION_HMAC_SECRET is not configured",
            )

        for packet in request_iterator:
            expected_signature = self._packet_signature(packet, secret)
            if not packet.signature_hmac or not hmac.compare_digest(
                packet.signature_hmac, expected_signature
            ):
                context.abort(
                    grpc.StatusCode.UNAUTHENTICATED,
                    "Telemetry packet HMAC signature is invalid",
                )

            node = ResourceNodePlot.objects.filter(node_code=packet.node_code).first()
            if node is None:
                context.abort(
                    grpc.StatusCode.NOT_FOUND,
                    f"Unknown telemetry node: {packet.node_code}",
                )

            if packet.metric_type not in TelemetryReading.MetricType.values:
                context.abort(
                    grpc.StatusCode.INVALID_ARGUMENT,
                    f"Unsupported metric type: {packet.metric_type}",
                )

            if not math.isfinite(packet.value):
                context.abort(
                    grpc.StatusCode.INVALID_ARGUMENT,
                    "Telemetry value must be a finite number",
                )
            if packet.metric_type == "MOISTURE" and not 0.0 <= packet.value <= 100.0:
                context.abort(
                    grpc.StatusCode.INVALID_ARGUMENT,
                    "Moisture must be between 0 and 100 percent",
                )
            if packet.metric_type == "FLOW" and packet.value < 0.0:
                context.abort(
                    grpc.StatusCode.INVALID_ARGUMENT,
                    "Flow must not be negative",
                )

            normalized_packet_governorate = packet.governorate.replace("_", " ").strip().casefold()
            normalized_node_governorate = node.coop.governorate.replace("_", " ").strip().casefold()
            if normalized_packet_governorate != normalized_node_governorate:
                context.abort(
                    grpc.StatusCode.PERMISSION_DENIED,
                    "Packet governorate does not match the registered node",
                )

            timestamp = parse_datetime(packet.iso_timestamp) if packet.iso_timestamp else None
            if timestamp is None:
                context.abort(
                    grpc.StatusCode.INVALID_ARGUMENT,
                    "iso_timestamp must be a valid ISO-8601 datetime",
                )
            if timezone.is_naive(timestamp):
                timestamp = timezone.make_aware(timestamp, timezone=timezone.get_current_timezone())

            TelemetryReading.objects.create(
                node=node,
                timestamp=timestamp,
                metric_type=packet.metric_type,
                value=packet.value,
                ingestion_protocol="gRPC",
            )

            accepted += 1

            if packet.metric_type == "MOISTURE" and packet.value < 35.0:
                anomaly_triggered = True
                thread_id = f"grpc-auto-{packet.node_code}-{accepted}"

                run_sovereign_agent_loop({
                    "thread_id": thread_id,
                    "node_code": packet.node_code,
                    "darja_input": (
                        f"Automated gRPC alert in {packet.governorate}: "
                        f"moisture dropped to {packet.value}%"
                    ),
                    "moisture_pct": float(packet.value),
                    "temp_c": 36.5,
                    "flow_l_min": 180.0,
                    "parsed_intent": {},
                    "anomaly_report": {},
                    "mcp_allocation": {},
                    "zk_receipt": {},
                    "skills_trace": [],
                    "final_explanation": "",
                })

        return pb2.IngestAck(
            accepted_count=accepted,
            anomaly_triggered=anomaly_triggered,
            agent_thread_id=thread_id,
        )

    def TriggerUrgentAudit(self, request, context):
        self._require_audit_token(context)
        node_exists = ResourceNodePlot.objects.filter(node_code=request.node_code).exists()
        if not node_exists:
            context.abort(
                grpc.StatusCode.NOT_FOUND,
                f"Unknown telemetry node: {request.node_code}",
            )
        if not request.reason.strip():
            context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "Audit reason must not be empty",
            )

        thread_id = f"grpc-urgent-{request.node_code}"

        res = run_sovereign_agent_loop({
            "thread_id": thread_id,
            "node_code": request.node_code,
            "darja_input": request.reason,
            "moisture_pct": 27.5,
            "temp_c": 37.8,
            "flow_l_min": 185.0,
            "parsed_intent": {},
            "anomaly_report": {},
            "mcp_allocation": {},
            "zk_receipt": {},
            "skills_trace": [],
            "final_explanation": "",
        })

        return pb2.AuditResponse(
            status="VERIFIED_AND_ANCHORED",
            tx_hash=res["zk_receipt"]["tx_hash"],
        )


def serve(port: int = 50051):
    if not os.environ.get("GRPC_INGESTION_HMAC_SECRET"):
        raise RuntimeError("GRPC_INGESTION_HMAC_SECRET must be configured")
    if not os.environ.get("GRPC_AUDIT_API_TOKEN"):
        raise RuntimeError("GRPC_AUDIT_API_TOKEN must be configured")

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=8))

    pb2_grpc.add_TelemetryIngestServiceServicer_to_server(
        TelemetryIngestServicer(), server
    )

    server.add_insecure_port(f"[::]:{port}")
    print(f"[TuniSovereign-AI gRPC Server] Listening on port {port}...")

    server.start()

    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        server.stop(0)


if __name__ == "__main__":
    serve()
