from django.core.management.base import BaseCommand

from tunisovereign_core.models import (
    CooperativeMembership,
    CooperativeUnit,
    ResourceNodePlot,
    StakeholderUser,
)


class Command(BaseCommand):
    help = "Create demo cooperatives and sensor nodes used by Track 1 simulators."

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
        node_specs = (("NODE-001", cooperative, owner, "Kasserine"),
                      ("NODE-002", cooperative, owner, "Kasserine"))
        sidi_coop, _ = CooperativeUnit.objects.get_or_create(
            name="Sidi Bouzid Demo Cooperative",
            defaults={"governorate": "Sidi Bouzid", "track_domain": "Track_01_Water_Agri",
                      "daily_quota_limit": 4000.0},
        )
        CooperativeMembership.objects.get_or_create(
            user=owner, cooperative=sidi_coop,
            defaults={"role": CooperativeMembership.MembershipRole.MANAGER},
        )
        node_specs += (("NODE-003", sidi_coop, owner, "Sidi Bouzid"),)
        for node_code, node_coop, node_owner, governorate in node_specs:
            ResourceNodePlot.objects.get_or_create(
                node_code=node_code,
                defaults={"coop": node_coop, "owner": node_owner,
                          "crop_or_sector_type": f"Demo telemetry node — {governorate}",
                          "allocated_share_pct": 10.0},
            )

        self.stdout.write(self.style.SUCCESS("Demo telemetry nodes NODE-001 to NODE-003 are ready."))
