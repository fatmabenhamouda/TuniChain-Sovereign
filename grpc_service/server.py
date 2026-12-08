"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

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

    def StreamTelemetry(self, request_iterator, context):
        accepted = 0
        anomaly_triggered = False
        thread_id = ""

        for packet in request_iterator:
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
