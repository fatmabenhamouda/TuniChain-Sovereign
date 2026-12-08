import os
import sys
import hashlib
import hmac
import math
from datetime import timedelta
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

    def _require_audit_token(self, context):
        expected = os.environ.get("GRPC_AUDIT_API_TOKEN", "")
        authorization = self._metadata_value(context, "authorization") or ""
        parts = authorization.split(None, 1)
        valid_scheme = len(parts) == 2 and parts[0].casefold() == "bearer"
        supplied = parts[1].strip() if valid_scheme else ""
        if not expected or not supplied or not valid_scheme or not hmac.compare_digest(supplied, expected):
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "A valid gRPC audit bearer token is required")

    @staticmethod
    def packet_signature(packet, secret):
        message = "|".join((packet.node_code, packet.governorate, packet.metric_type,
                            format(packet.value, ".12g"), packet.iso_timestamp))
        return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()

    def StreamTelemetry(self, request_iterator, context):
        accepted = 0
        anomaly_triggered = False
        thread_id = ""
        secret = os.getenv("TELEMETRY_HMAC_SECRET", "")
        if not secret:
            context.abort(grpc.StatusCode.FAILED_PRECONDITION, "TELEMETRY_HMAC_SECRET is not configured")

        for packet in request_iterator:
            expected_signature = self.packet_signature(packet, secret)
            if not hmac.compare_digest(packet.signature_hmac, expected_signature):
                context.abort(grpc.StatusCode.UNAUTHENTICATED, "Invalid telemetry HMAC signature")

            node = ResourceNodePlot.objects.filter(node_code=packet.node_code).first()
            if node is None:
                context.abort(
                    grpc.StatusCode.NOT_FOUND,
                    f"Unknown telemetry node: {packet.node_code}",
                )

            if packet.governorate.strip().casefold() != node.coop.governorate.strip().casefold():
                context.abort(grpc.StatusCode.PERMISSION_DENIED, "Packet governorate does not match node")

            if packet.metric_type not in TelemetryReading.MetricType.values:
                context.abort(
                    grpc.StatusCode.INVALID_ARGUMENT,
                    f"Unsupported metric type: {packet.metric_type}",
                )

            if not math.isfinite(packet.value):
                context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Telemetry value must be a finite number")
            if packet.metric_type == "MOISTURE" and not 0.0 <= packet.value <= 100.0:
                context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Moisture must be between 0 and 100 percent")
            if packet.metric_type == "FLOW" and packet.value < 0.0:
                context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Flow must not be negative")

            packet_governorate = packet.governorate.replace("_", " ").strip().casefold()
            node_governorate = node.coop.governorate.replace("_", " ").strip().casefold()
            if packet_governorate != node_governorate:
                context.abort(grpc.StatusCode.PERMISSION_DENIED, "Packet governorate does not match node")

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

            if packet.metric_type == "MOISTURE":
                history = list(
                    TelemetryReading.objects.filter(
                        node=node, metric_type="MOISTURE",
                        timestamp__gte=timestamp - timedelta(hours=2),
                        timestamp__lte=timestamp,
                    ).order_by("timestamp").values("timestamp", "value")
                )
                two_hour_drop = bool(history) and (
                    float(history[0]["value"]) - float(packet.value) > 12.0
                )
                if packet.value < 35.0 or two_hour_drop:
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
                    "telemetry_history": [
                        {"timestamp": item["timestamp"].isoformat(),
                         "moisture_pct": item["value"]} for item in history
                    ],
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
        if not ResourceNodePlot.objects.filter(node_code=request.node_code).exists():
            context.abort(grpc.StatusCode.NOT_FOUND, f"Unknown telemetry node: {request.node_code}")
        if not request.reason.strip():
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Audit reason must not be empty")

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
    if not os.environ.get("TELEMETRY_HMAC_SECRET"):
        raise RuntimeError("TELEMETRY_HMAC_SECRET must be configured")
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
