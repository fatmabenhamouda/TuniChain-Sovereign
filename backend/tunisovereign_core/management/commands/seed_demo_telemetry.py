"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

from django.core.management.base import BaseCommand

from tunisovereign_core.models import (
    CooperativeMembership,
    CooperativeUnit,
    ResourceNodePlot,
    StakeholderUser,
)


class Command(BaseCommand):
    help = "Create the demo cooperative and NODE-001 required by the gRPC client."

    def handle(self, *args, **options):
        owner, owner_created = StakeholderUser.objects.get_or_create(
            username="grpc-demo-owner",
            defaults={
                "email": "grpc-demo-owner@example.invalid",
                "role": StakeholderUser.Role.COOP_MEMBER,
                "governorate": "Kasserine",
            },
        )
        if owner_created:
            owner.set_unusable_password()
            owner.save(update_fields=["password"])

        cooperative, _ = CooperativeUnit.objects.get_or_create(
            name="gRPC Demo Cooperative",
            defaults={
                "governorate": "Kasserine",
                "track_domain": "Track_01_Water_Agri",
                "daily_quota_limit": 4200.0,
            },
        )
        CooperativeMembership.objects.get_or_create(
            user=owner,
            cooperative=cooperative,
            defaults={"role": CooperativeMembership.MembershipRole.MANAGER},
        )
        ResourceNodePlot.objects.get_or_create(
            node_code="NODE-001",
            defaults={
                "coop": cooperative,
                "owner": owner,
                "crop_or_sector_type": "Demo telemetry node",
                "allocated_share_pct": 10.0,
            },
        )

        self.stdout.write(self.style.SUCCESS("Demo telemetry node NODE-001 is ready."))
