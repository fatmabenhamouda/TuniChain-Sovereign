"""Fan out persisted domain events to authorized Channels groups."""

import logging
import re

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import AnomalyAndForecastEvent, TelemetryReading

logger = logging.getLogger(__name__)


def _slug(value):
    return re.sub(r"[^a-zA-Z0-9_-]", "_", str(value)).strip("_").lower()


def _publish(groups, payload):
    layer = get_channel_layer()
    if not layer:
        return
    try:
        for group in groups:
            async_to_sync(layer.group_send)(
                group, {"type": "domain.event", "payload": payload}
            )
    except Exception:
        logger.exception("Could not publish a Channels domain event")


@receiver(post_save, sender=TelemetryReading)
def publish_telemetry_reading(sender, instance, created, **kwargs):
    if not created:
        return
    node = instance.node
    payload = {
        "type": "telemetry.reading",
        "node_code": node.node_code,
        "governorate": node.coop.governorate,
        "timestamp": instance.timestamp.isoformat(),
        "metric_type": instance.metric_type,
        "value": instance.value,
        "ingestion_protocol": instance.ingestion_protocol,
    }
    _publish(
        [
            "telemetry_all",
            f"telemetry_gov_{_slug(node.coop.governorate)}",
            f"telemetry_coop_{node.coop_id}",
        ],
        payload,
    )


@receiver(post_save, sender=AnomalyAndForecastEvent)
def publish_anomaly(sender, instance, created, **kwargs):
    if not created:
        return
    node = instance.node
    payload = {
        "type": "anomaly.detected",
        "node_code": node.node_code,
        "governorate": node.coop.governorate,
        "detected_at": instance.detected_at.isoformat(),
        "severity": instance.severity,
        "anomaly_type": instance.anomaly_type,
        "isolation_forest_score": instance.isolation_forest_score,
    }
    _publish(
        [
            "telemetry_all",
            f"telemetry_gov_{_slug(node.coop.governorate)}",
            f"telemetry_coop_{node.coop_id}",
        ],
        payload,
    )
