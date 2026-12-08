
import strawberry
from typing import List, Optional
from strawberry.dataloader import DataLoader
from strawberry.types import Info
from asgiref.sync import sync_to_async

from tunisovereign_core.models import (
    CooperativeUnit,
    AgentLoopExecution,
    ResourceNodePlot,
    TelemetryReading,
    AnomalyAndForecastEvent,
)


@strawberry.type
class ZKReceiptType:
    zk_commitment_hash: str
    tx_hash: str
    block_number: int
    network_name: str
    is_verified_on_chain: bool


@strawberry.type
class AgentExecutionType:
    thread_id: str
    trigger_source: str
    darja_transcript: str
    final_recommendation: str
    confidence_score: float
    zk_receipt: Optional[ZKReceiptType]


@strawberry.type
class GovernorateCoopGraphType:
    name: str
    governorate: str
    track_domain: str
    daily_quota_limit: float
    recent_agent_executions: List[AgentExecutionType]
    resource_nodes: List["ResourceNodeGraphType"]


@strawberry.type
class TelemetryReadingGraphType:
    timestamp: str
    metric_type: str
    value: float
    ingestion_protocol: str


@strawberry.type
class AnomalyGraphType:
    detected_at: str
    anomaly_type: str
    severity: str
    isolation_forest_score: float


@strawberry.type
class ResourceNodeGraphType:
    node_code: str
    crop_or_sector_type: str
    latest_telemetry: List[TelemetryReadingGraphType]
    recent_anomalies: List[AnomalyGraphType]


@sync_to_async
def batch_load_nodes(coop_ids: List[str]):
    nodes = ResourceNodePlot.objects.filter(coop_id__in=coop_ids).order_by("node_code")
    results = {str(coop_id): [] for coop_id in coop_ids}
    for node in nodes:
        results[str(node.coop_id)].append(ResourceNodeGraphType(
            node_code=node.node_code,
            crop_or_sector_type=node.crop_or_sector_type,
            latest_telemetry=[], recent_anomalies=[],
        ))
    return [results[str(coop_id)] for coop_id in coop_ids]


@sync_to_async
def batch_load_readings(node_codes: List[str]):
    results = {code: [] for code in node_codes}
    counts = {code: 0 for code in node_codes}
    for row in TelemetryReading.objects.filter(node__node_code__in=node_codes).select_related("node").order_by("node__node_code", "-timestamp"):
        code = row.node.node_code
        if counts[code] < 10:
            results[code].append(TelemetryReadingGraphType(
                timestamp=row.timestamp.isoformat(), metric_type=row.metric_type,
                value=row.value, ingestion_protocol=row.ingestion_protocol,
            ))
            counts[code] += 1
    return [results[code] for code in node_codes]


@sync_to_async
def batch_load_anomalies(node_codes: List[str]):
    results = {code: [] for code in node_codes}
    counts = {code: 0 for code in node_codes}
    for row in AnomalyAndForecastEvent.objects.filter(node__node_code__in=node_codes).select_related("node").order_by("node__node_code", "-detected_at"):
        code = row.node.node_code
        if counts[code] < 10:
            results[code].append(AnomalyGraphType(
                detected_at=row.detected_at.isoformat(), anomaly_type=row.anomaly_type,
                severity=row.severity, isolation_forest_score=row.isolation_forest_score,
            ))
            counts[code] += 1
    return [results[code] for code in node_codes]


@sync_to_async
def batch_load_executions(coop_ids: List[str]):
    executions = (
    AgentLoopExecution.objects
        .filter(coop_id__in=coop_ids)
        .select_related("zk_receipt")
        .order_by("-created_at")
    )
        
    results = {str(coop_id): [] for coop_id in coop_ids}

    for execution in executions:
        if len(results[str(execution.coop_id)]) >= 10:
            continue
        receipt = getattr(execution, "zk_receipt", None)

        receipt_data = None
        if receipt:
            receipt_data = ZKReceiptType(
                zk_commitment_hash=receipt.zk_commitment_hash,
                tx_hash=receipt.tx_hash,
                block_number=receipt.block_number,
                network_name=receipt.network_name,
                is_verified_on_chain=receipt.is_verified_on_chain,
            )

        results[str(execution.coop_id)].append(
            AgentExecutionType(
                thread_id=execution.thread_id,
                trigger_source=execution.trigger_source,
                darja_transcript=execution.darja_transcript,
                final_recommendation=execution.final_recommendation,
                confidence_score=execution.confidence_score,
                zk_receipt=receipt_data,
            )
        )

    return [results[str(coop_id)] for coop_id in coop_ids]


@strawberry.type
class Query:

    @strawberry.field
    async def governorate_cooperatives(
        self,
        info: Info,
        governorate: Optional[str] = None,
    ) -> List[GovernorateCoopGraphType]:

        request = getattr(info.context, "request", None)
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            raise PermissionError("Authentication is required to query cooperatives.")

        cooperatives_query = CooperativeUnit.objects.filter(
            **({"governorate__iexact": governorate} if governorate else {})
        )
        if user.role == "NATIONAL_ADMIN":
            pass
        elif user.role == "REGIONAL_AUDITOR":
            cooperatives_query = cooperatives_query.filter(
                governorate__iexact=user.governorate
            )
        elif user.role == "COOP_MEMBER":
            cooperatives_query = cooperatives_query.filter(
                memberships__user=user, memberships__is_active=True
            ).distinct()
        else:
            raise PermissionError("This account role cannot query cooperatives.")

        cooperatives = await sync_to_async(list)(cooperatives_query)

        loader = DataLoader(load_fn=batch_load_executions)
        node_loader = DataLoader(load_fn=batch_load_nodes)

        executions_by_coop = await loader.load_many(
            [str(coop.id) for coop in cooperatives]
        )
        nodes_by_coop = await node_loader.load_many([str(coop.id) for coop in cooperatives])
        node_codes = [node.node_code for nodes in nodes_by_coop for node in nodes]
        reading_loader = DataLoader(load_fn=batch_load_readings)
        anomaly_loader = DataLoader(load_fn=batch_load_anomalies)
        readings = await reading_loader.load_many(node_codes)
        anomalies = await anomaly_loader.load_many(node_codes)
        details = {code: (reading, anomaly) for code, reading, anomaly
                   in zip(node_codes, readings, anomalies)}
        for nodes in nodes_by_coop:
            for node in nodes:
                node.latest_telemetry, node.recent_anomalies = details[node.node_code]

        return [
            GovernorateCoopGraphType(
                name=coop.name,
                governorate=coop.governorate,
                track_domain=coop.track_domain,
                daily_quota_limit=coop.daily_quota_limit,
                recent_agent_executions=executions,
                resource_nodes=nodes,
            )
            for coop, executions, nodes in zip(cooperatives, executions_by_coop, nodes_by_coop)
        ]


schema = strawberry.Schema(query=Query)
