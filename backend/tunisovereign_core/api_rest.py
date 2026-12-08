"""
Django 6 REST API Layer (Django REST Framework + SimpleJWT)
Exposes:
- POST /api/auth/register/ and POST /api/auth/login/ (Custom JWT claims: role, governorate, wallet_address)
- GET/POST /api/v1/cooperatives/, /api/v1/telemetry/, /api/v1/anomalies/, /api/v1/zk-receipts/
- POST /api/v1/darja-intent/ (Ingests Tunisian Darja voice transcript or text and triggers LangGraph loop)
"""
import hashlib
import base64
import binascii
import math
import uuid

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, viewsets, permissions, status, generics
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework.filters import SearchFilter, OrderingFilter

from .models import (
    StakeholderUser,
    CooperativeUnit,
    ResourceNodePlot,
    TelemetryReading,
    AnomalyAndForecastEvent,
    AgentLoopExecution,
    OnChainZKReceipt,
)
from agent.langgraph_agent import run_sovereign_agent_loop
from agent.llm_client import transcribe_darja_audio


def _recent_node_telemetry(node, limit=24):
    """Return recent complete moisture/temperature/flow rows for one node."""
    if node is None:
        return []
    rows = (
        TelemetryReading.objects.filter(
            node=node,
            metric_type__in=("MOISTURE", "TEMP", "FLOW"),
        )
        .order_by("-timestamp")
        .values("timestamp", "metric_type", "value")[: limit * 3]
    )
    grouped = {}
    for row in rows:
        grouped.setdefault(row["timestamp"], {})[row["metric_type"]] = row["value"]
    history = [
        {
            "timestamp": timestamp.isoformat(),
            "moisture_pct": values["MOISTURE"],
            "temp_c": values["TEMP"],
            "flow_l_min": values["FLOW"],
        }
        for timestamp, values in sorted(grouped.items())
        if {"MOISTURE", "TEMP", "FLOW"}.issubset(values)
    ]
    return history[-limit:]

# ============================================================================
# 0. User Registration Serializer
# ============================================================================
class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        required=True,
        min_length=8
    )

    class Meta:
        model = StakeholderUser
        fields = ("username", "email", "password")

    def create(self, validated_data):
        user = StakeholderUser(
            username=validated_data["username"],
            email=validated_data.get("email", ""),
            role=StakeholderUser.Role.COOP_MEMBER,
        )
        user.set_password(validated_data["password"])
        user.save()
        return user

# ============================================================================
# 0. User Registration View
# ============================================================================
class RegisterView(generics.CreateAPIView):
    queryset = StakeholderUser.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]

# ============================================================================
# 1. Custom SimpleJWT Claims Serializer (Role, Governorate & Wallet Address)
# ============================================================================
class SovereignTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user: StakeholderUser):
        token = super().get_token(user)
        token["role"] = user.role
        token["governorate"] = user.governorate
        token["wallet_address"] = user.wallet_address or ""
        token["preferred_dialect"] = user.preferred_dialect
        return token


class SovereignTokenObtainPairView(TokenObtainPairView):
    serializer_class = SovereignTokenObtainPairSerializer


# ============================================================================
# 2. Role-Based Permission Classes
# ============================================================================
class IsCoopMember(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)



class IsRegionalAuditor(permissions.BasePermission):
    def has_permission(self, request, view):
        user = request.user

        return bool(
            user
            and user.is_authenticated
            and user.role in ("REGIONAL_AUDITOR", "NATIONAL_ADMIN")
            and request.method in permissions.SAFE_METHODS
        )



class IsNationalAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == "NATIONAL_ADMIN"
        )

class ZKReceiptPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        user = request.user

        return bool(
            user
            and user.is_authenticated
            and user.role in (
                "COOP_MEMBER",
                "REGIONAL_AUDITOR",
                "NATIONAL_ADMIN",
            )
            and request.method in permissions.SAFE_METHODS
        )

class CooperativeUnitPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated:
            return False

        if user.role == "NATIONAL_ADMIN":
            return True

        if user.role in ("COOP_MEMBER", "REGIONAL_AUDITOR"):
            return request.method in permissions.SAFE_METHODS

        return False

    def has_object_permission(self, request, view, obj):
        user = request.user

        if user.role == "NATIONAL_ADMIN":
            return True

        if user.role == "COOP_MEMBER":
            return obj.memberships.filter(
                user=user,
                is_active=True
            ).exists()

        if user.role == "REGIONAL_AUDITOR":
            return obj.governorate == user.governorate

        return False


class TelemetryReadingPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated:
            return False

        if user.role in (
            "COOP_MEMBER",
            "REGIONAL_AUDITOR",
            "NATIONAL_ADMIN",
        ):
            return request.method in permissions.SAFE_METHODS

        return False



# ============================================================================
# 3. Model Serializers
# ============================================================================
class CooperativeUnitSerializer(serializers.ModelSerializer):
    def validate_daily_quota_limit(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "Daily quota limit must be greater than zero."
            )
        return value
    class Meta:
        model = CooperativeUnit
        fields = "__all__"
        read_only_fields = ("id", "created_at")


class ResourceNodePlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceNodePlot
        fields = "__all__"
        read_only_fields = ("id", "owner", "coop")


class TelemetryReadingSerializer(serializers.ModelSerializer):
    node_code = serializers.CharField(source="node.node_code", read_only=True)
    governorate = serializers.CharField(source="node.coop.governorate", read_only=True)

    class Meta:
        model = TelemetryReading
        fields = ("id", "node", "timestamp", "metric_type", "value", "ingestion_protocol", "node_code", "governorate")
        read_only_fields = ("id", "timestamp", "value", "ingestion_protocol")


class AnomalyAndForecastEventSerializer(serializers.ModelSerializer):
    node_code = serializers.CharField(source="node.node_code", read_only=True)
    governorate = serializers.CharField(source="node.coop.governorate", read_only=True)

    class Meta:
        model = AnomalyAndForecastEvent
        fields = ("id", "node", "detected_at", "anomaly_type", "severity", "isolation_forest_score", "forecasted_deficit_24h", "forecast_next_json", "node_code", "governorate")
        read_only_fields = (
            "id",
            "node",
            "detected_at",
            "anomaly_type",
            "severity",
            "isolation_forest_score",
            "forecasted_deficit_24h",
            "forecast_next_json",
        )


class OnChainZKReceiptSerializer(serializers.ModelSerializer):
    class Meta:
        model = OnChainZKReceipt
        fields = "__all__"
        read_only_fields = (
            "id",
            "agent_execution",
            "zk_commitment_hash",
            "public_inputs_json",
            "tx_hash",
            "block_number",
            "network_name",
            "is_verified_on_chain",
        )


class AgentLoopExecutionSerializer(serializers.ModelSerializer):
    zk_receipt = OnChainZKReceiptSerializer(read_only=True)

    class Meta:
        model = AgentLoopExecution
        fields = "__all__"
        read_only_fields = (
            "id",
            "coop",
            "node",
            "thread_id",
            "trigger_source",
            "darja_transcript",
            "parsed_intent_json",
            "mcp_tools_invoked",
            "skills_executed",
            "final_recommendation",
            "confidence_score",
            "created_at",
        )



# ============================================================================
# 4. DRF ViewSets & Darja Intent Webhook
# ============================================================================

class CooperativeUnitViewSet(viewsets.ModelViewSet):
    serializer_class = CooperativeUnitSerializer
    permission_classes = [CooperativeUnitPermission]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "governorate", "track_domain"]
    ordering_fields = ["name", "governorate", "created_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        user = self.request.user

        if user.role == "NATIONAL_ADMIN":
            return CooperativeUnit.objects.all()

        if user.role == "COOP_MEMBER":
            return CooperativeUnit.objects.filter(
                memberships__user=user,
                memberships__is_active=True
            ).distinct()

        if user.role == "REGIONAL_AUDITOR":
            return CooperativeUnit.objects.filter(
                governorate=user.governorate
            )

        return CooperativeUnit.objects.none()


class TelemetryReadingViewSet(viewsets.ModelViewSet):
    serializer_class = TelemetryReadingSerializer
    permission_classes = [TelemetryReadingPermission]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = [
        "metric_type",
        "ingestion_protocol",
        "node__node_code",
        "node__crop_or_sector_type",
    ]
    ordering_fields = ["timestamp", "value", "metric_type"]
    ordering = ["-timestamp"]

    def get_queryset(self):
        user = self.request.user

        queryset = TelemetryReading.objects.select_related(
            "node", "node__coop"
        )

        if user.role == "NATIONAL_ADMIN":
            return queryset

        if user.role == "COOP_MEMBER":
            return queryset.filter(
                node__coop__memberships__user=user,
                node__coop__memberships__is_active=True,
            ).distinct()

        if user.role == "REGIONAL_AUDITOR":
            return queryset.filter(
                node__coop__governorate=user.governorate
            )

        return queryset.none()


class AnomalyAndForecastEventViewSet(viewsets.ModelViewSet):
    serializer_class = AnomalyAndForecastEventSerializer
    permission_classes = [IsRegionalAuditor]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["anomaly_type", "severity", "node__node_code"]
    ordering_fields = [
        "detected_at",
        "severity",
        "isolation_forest_score",
        "forecasted_deficit_24h",
    ]
    ordering = ["-detected_at"]

    def get_queryset(self):
        user = self.request.user

        queryset = AnomalyAndForecastEvent.objects.select_related(
            "node", "node__coop"
        )

        if user.role == "NATIONAL_ADMIN":
            return queryset

        if user.role == "REGIONAL_AUDITOR":
            return queryset.filter(
                node__coop__governorate=user.governorate
            )

        return queryset.none()


class OnChainZKReceiptViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = OnChainZKReceiptSerializer
    permission_classes = [ZKReceiptPermission]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["network_name", "tx_hash", "zk_commitment_hash"]
    ordering_fields = ["block_number", "network_name"]
    ordering = ["-block_number"]

    def get_queryset(self):
        user = self.request.user

        queryset = OnChainZKReceipt.objects.select_related(
            "agent_execution",
            "agent_execution__coop",
        )

        if user.role == "NATIONAL_ADMIN":
            return queryset

        if user.role == "COOP_MEMBER":
            return queryset.filter(
                agent_execution__coop__memberships__user=user,
                agent_execution__coop__memberships__is_active=True,
            ).distinct()

        if user.role == "REGIONAL_AUDITOR":
            return queryset.filter(
                agent_execution__coop__governorate=user.governorate
            )

        return queryset.none()


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def darja_intent_webhook(request):
    """
    POST /api/v1/darja-intent/
    Accepts a Tunisian Darja transcript and sensor telemetry snapshot,
    executes the stateful LangGraph loop + FastMCP tool + ZK settlement skill,
    and returns the structured execution trace and on-chain receipt.
    """
    payload = request.data
    node_code = payload.get("node_code", "KAS-SBEITLA-PLOT-04")
    node = (
        ResourceNodePlot.objects.select_related("coop")
        .filter(node_code=node_code)
        .first()
    )
    cooperative_id = payload.get("cooperative_id")
    if node and cooperative_id and str(node.coop_id) != str(cooperative_id):
        return Response(
            {"detail": "node_code does not belong to cooperative_id."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if node is None:
        return Response(
            {"detail": "node_code must identify a registered telemetry node."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    cooperative = node.coop

    user = request.user
    if user.role == "COOP_MEMBER":
        is_member = cooperative.memberships.filter(
            user=user, is_active=True
        ).exists()
        if not is_member:
            return Response(
                {"detail": "You are not an active member of this cooperative."},
                status=status.HTTP_403_FORBIDDEN,
            )
    elif user.role == "REGIONAL_AUDITOR":
        return Response(
            {"detail": "Regional auditors cannot execute settlement workflows."},
            status=status.HTTP_403_FORBIDDEN,
        )
    elif user.role not in {"NATIONAL_ADMIN", "AGENT_SERVICE"}:
        return Response(
            {"detail": "This account cannot execute settlement workflows."},
            status=status.HTTP_403_FORBIDDEN,
        )
    try:
        moisture_pct = float(payload.get("moisture_pct", 28.4))
        temp_c = float(payload.get("temp_c", 37.2))
        flow_l_min = float(payload.get("flow_l_min", 182.0))
    except (TypeError, ValueError):
        return Response(
            {"detail": "Telemetry values must be numeric."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if (
        not all(math.isfinite(value) for value in (moisture_pct, temp_c, flow_l_min))
        or not 0.0 <= moisture_pct <= 100.0
        or flow_l_min < 0.0
    ):
        return Response(
            {"detail": "Telemetry values are outside the supported range."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    audio_base64 = payload.get("audio_base64")
    if audio_base64:
        try:
            audio_bytes = base64.b64decode(audio_base64, validate=True)
        except (binascii.Error, ValueError):
            return Response(
                {"detail": "audio_base64 must be valid base64-encoded audio."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(audio_bytes) > 25 * 1024 * 1024:
            return Response(
                {"detail": "Audio uploads must be 25 MB or smaller."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        try:
            darja_input = transcribe_darja_audio(
                audio_bytes, payload.get("audio_filename", "audio.wav")
            )
        except (RuntimeError, ValueError) as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
    else:
        darja_input = payload.get(
            "darja_input",
            "Ya khouya fi Kasserine el sonda habtet 28% wel skhana 37 darja, lazmenna maa urgent!",
        )
    if not isinstance(darja_input, str) or not darja_input.strip():
        return Response(
            {"detail": "darja_input must be a non-empty transcript."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    client_thread_id = str(payload.get("thread_id") or uuid.uuid4().hex)
    thread_id = hashlib.sha256(
        f"{cooperative.pk}:{user.pk}:{client_thread_id}".encode("utf-8")
    ).hexdigest()
    state_out = run_sovereign_agent_loop({
        "thread_id": thread_id,
        "node_code": node_code,
        "darja_input": darja_input,
        "moisture_pct": moisture_pct,
        "temp_c": temp_c,
        "flow_l_min": flow_l_min,
        "telemetry_history": _recent_node_telemetry(node),
        "parsed_intent": {},
        "anomaly_report": {},
        "mcp_allocation": {},
        "zk_receipt": {},
        "skills_trace": [],
        "final_explanation": "",
    })

    now = timezone.now()
    anomaly_report = state_out.get("anomaly_report", {})
    forecast = anomaly_report.get("forecast_next", {})
    with transaction.atomic():
        if node:
            TelemetryReading.objects.bulk_create(
                [
                    TelemetryReading(
                        node=node,
                        timestamp=now,
                        metric_type=metric_type,
                        value=value,
                        ingestion_protocol="agent-webhook",
                    )
                    for metric_type, value in (
                        ("MOISTURE", moisture_pct),
                        ("TEMP", temp_c),
                        ("FLOW", flow_l_min),
                    )
                ]
            )
            if anomaly_report.get("is_anomaly") or forecast:
                severity = anomaly_report.get("severity", "LOW")
                AnomalyAndForecastEvent.objects.create(
                    node=node,
                    anomaly_type=(
                        anomaly_report.get("diagnosis")
                        or ("FORECAST" if forecast else "ML_ANOMALY")
                    )[:64],
                    severity=severity,
                    isolation_forest_score=float(
                        anomaly_report.get(
                            "isolation_forest_score",
                            anomaly_report.get("anomaly_confidence", 0.0),
                        )
                    ),
                    forecasted_deficit_24h=0.0,
                    forecast_next_json=forecast,
                )

        execution = AgentLoopExecution.objects.create(
            coop=cooperative,
            node=node,
            thread_id=thread_id,
            trigger_source="DARJA_WEBHOOK",
            darja_transcript=darja_input,
            parsed_intent_json=state_out.get("parsed_intent", {}),
            mcp_tools_invoked=[
                item for item in state_out.get("skills_trace", [])
                if item.startswith("MCP::")
            ],
            skills_executed=state_out.get("skills_trace", []),
            final_recommendation=state_out.get("final_explanation", ""),
            confidence_score=float(anomaly_report.get("anomaly_confidence", 0.0)),
        )
        receipt_data = state_out.get("zk_receipt", {})
        if receipt_data.get("is_verified_on_chain"):
            receipt = OnChainZKReceipt.objects.create(
                agent_execution=execution,
                zk_commitment_hash=receipt_data["zk_commitment_hash"],
                public_inputs_json=receipt_data.get("public_inputs", {}),
                tx_hash=receipt_data["tx_hash"],
                block_number=receipt_data["block_number"],
                network_name=receipt_data["network"][:32],
                is_verified_on_chain=True,
            )
            state_out["persisted_receipt_id"] = receipt.pk
        state_out["persisted_execution_id"] = execution.pk
    return Response(state_out, status=status.HTTP_200_OK)
