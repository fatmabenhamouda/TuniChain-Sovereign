"""Authenticated WebSocket feed for telemetry and anomaly events."""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .models import CooperativeMembership, StakeholderUser


@database_sync_to_async
def _active_coop_groups(user_id):
    return list(
        CooperativeMembership.objects.filter(user_id=user_id, is_active=True)
        .values_list("cooperative_id", flat=True)
    )


def _slug(value):
    return "".join(char.lower() if char.isalnum() else "_" for char in str(value)).strip("_")


class TelemetryConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        self.joined_groups = []
        if user.role == StakeholderUser.Role.NATIONAL_ADMIN:
            self.joined_groups.append("telemetry_all")
        elif user.role == StakeholderUser.Role.REGIONAL_AUDITOR:
            self.joined_groups.append(f"telemetry_gov_{_slug(user.governorate)}")
        elif user.role == StakeholderUser.Role.COOP_MEMBER:
            coop_ids = await _active_coop_groups(user.pk)
            self.joined_groups.extend(f"telemetry_coop_{coop_id}" for coop_id in coop_ids)
        else:
            await self.close(code=4403)
            return

        for group in self.joined_groups:
            await self.channel_layer.group_add(group, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        for group in getattr(self, "joined_groups", []):
            await self.channel_layer.group_discard(group, self.channel_name)

    async def domain_event(self, event):
        await self.send_json(event["payload"])
