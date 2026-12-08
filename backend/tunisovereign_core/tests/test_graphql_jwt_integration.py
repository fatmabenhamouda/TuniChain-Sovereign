from django.test import TestCase
from rest_framework_simplejwt.tokens import AccessToken

from tunisovereign_core.models import (
    CooperativeMembership,
    CooperativeUnit,
    StakeholderUser,
)


class GraphQLJWTIntegrationTests(TestCase):
    query = "{ governorateCooperatives { name governorate } }"

    @classmethod
    def setUpTestData(cls):
        cls.kasserine = CooperativeUnit.objects.create(
            name="Kasserine Water Cooperative",
            governorate="Kasserine",
            daily_quota_limit=1000,
        )
        cls.gafsa = CooperativeUnit.objects.create(
            name="Gafsa Water Cooperative",
            governorate="Gafsa",
            daily_quota_limit=800,
        )
        cls.admin = StakeholderUser.objects.create_user(
            username="graphql-admin",
            password="test-password",
            role="NATIONAL_ADMIN",
        )
        cls.auditor = StakeholderUser.objects.create_user(
            username="graphql-auditor",
            password="test-password",
            role="REGIONAL_AUDITOR",
            governorate="Gafsa",
        )
        cls.member = StakeholderUser.objects.create_user(
            username="graphql-member",
            password="test-password",
            role="COOP_MEMBER",
        )
        cls.agent = StakeholderUser.objects.create_user(
            username="graphql-agent",
            password="test-password",
            role="AGENT_SERVICE",
        )
        CooperativeMembership.objects.create(
            user=cls.member,
            cooperative=cls.kasserine,
            is_active=True,
        )
        CooperativeMembership.objects.create(
            user=cls.member,
            cooperative=cls.gafsa,
            is_active=False,
        )

    def query_with_token(self, user):
        token = AccessToken.for_user(user)
        return self.client.get(
            "/graphql/",
            {"query": self.query},
            HTTP_AUTHORIZATION=f"Bearer {token}",
        ).json()

    def test_anonymous_request_is_rejected(self):
        result = self.client.get("/graphql/", {"query": self.query}).json()

        self.assertIn("Authentication is required", result["errors"][0]["message"])

    def test_national_admin_can_read_all_cooperatives(self):
        result = self.query_with_token(self.admin)

        names = {row["name"] for row in result["data"]["governorateCooperatives"]}
        self.assertEqual(names, {"Kasserine Water Cooperative", "Gafsa Water Cooperative"})

    def test_regional_auditor_is_limited_to_their_governorate(self):
        result = self.query_with_token(self.auditor)

        rows = result["data"]["governorateCooperatives"]
        self.assertEqual([row["governorate"] for row in rows], ["Gafsa"])

    def test_member_only_sees_cooperatives_with_active_membership(self):
        result = self.query_with_token(self.member)

        rows = result["data"]["governorateCooperatives"]
        self.assertEqual([row["name"] for row in rows], ["Kasserine Water Cooperative"])

    def test_agent_service_cannot_read_cooperatives(self):
        result = self.query_with_token(self.agent)

        self.assertIn("cannot query cooperatives", result["errors"][0]["message"])
