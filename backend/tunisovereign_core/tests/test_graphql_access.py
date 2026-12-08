"""Role-based authorization tests for the Strawberry GraphQL API."""

import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = BACKEND_ROOT.parent
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(BACKEND_ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tunisovereign_config.settings")
os.environ.setdefault("DJANGO_SECRET_KEY", "ci-test-secret-key-not-for-production")

import django

django.setup()

from tunisovereign_core.schema_graphql import Query, batch_load_executions, schema


class GraphQLAuthorizationTests(unittest.IsolatedAsyncioTestCase):
    async def execute_cooperatives_query(self, user):
        request = SimpleNamespace(user=user)
        return await schema.execute(
            "{ governorateCooperatives { name } }",
            context_value=SimpleNamespace(request=request),
        )

    async def test_anonymous_user_cannot_query_cooperatives(self):
        result = await self.execute_cooperatives_query(
            SimpleNamespace(is_authenticated=False)
        )
        self.assertIsNotNone(result.errors)
        self.assertIn("Authentication is required", str(result.errors))

    async def test_agent_service_role_cannot_query_cooperatives(self):
        result = await self.execute_cooperatives_query(
            SimpleNamespace(is_authenticated=True, role="AGENT_SERVICE")
        )
        self.assertIsNotNone(result.errors)
        self.assertIn("This account role cannot query cooperatives", str(result.errors))

    async def _run_role_query(self, role, governorate="Kasserine"):
        user = SimpleNamespace(
            is_authenticated=True,
            role=role,
            governorate=governorate,
        )
        info = SimpleNamespace(context=SimpleNamespace(request=SimpleNamespace(user=user)))
        queryset = MagicMock()
        queryset.__iter__.return_value = iter([])
        queryset.filter.return_value = queryset
        queryset.distinct.return_value = queryset

        async def async_list(values):
            return list(values)

        with (
            patch("tunisovereign_core.schema_graphql.CooperativeUnit.objects") as manager,
            patch("tunisovereign_core.schema_graphql.sync_to_async", side_effect=lambda fn: async_list),
        ):
            manager.filter.return_value = queryset
            result = await Query().governorate_cooperatives(info)
        return manager, queryset, result, user

    async def test_national_admin_can_query_all_cooperatives(self):
        manager, queryset, result, _ = await self._run_role_query("NATIONAL_ADMIN")
        manager.filter.assert_called_once_with()
        queryset.filter.assert_not_called()
        self.assertEqual(result, [])

    async def test_regional_auditor_is_scoped_to_own_governorate(self):
        manager, queryset, result, _ = await self._run_role_query(
            "REGIONAL_AUDITOR", "Gafsa"
        )
        manager.filter.assert_called_once_with()
        queryset.filter.assert_called_once_with(governorate__iexact="Gafsa")
        self.assertEqual(result, [])

    async def test_coop_member_is_scoped_to_active_memberships(self):
        manager, queryset, result, user = await self._run_role_query("COOP_MEMBER")
        manager.filter.assert_called_once_with()
        queryset.filter.assert_called_once_with(
            memberships__user=user,
            memberships__is_active=True,
        )
        queryset.distinct.assert_called_once_with()
        self.assertEqual(result, [])


class GraphQLRecentExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_recent_executions_are_limited_to_ten_per_cooperative(self):
        executions = [
            SimpleNamespace(
                coop_id="coop-1",
                thread_id=f"thread-{index}",
                trigger_source="DARJA_WEBHOOK",
                final_recommendation=f"Recommendation {index}",
                confidence_score=0.9,
                zk_receipt=None,
            )
            for index in range(12)
        ]
        queryset = MagicMock()
        queryset.select_related.return_value.order_by.return_value = executions

        with patch(
            "tunisovereign_core.schema_graphql.AgentLoopExecution.objects"
        ) as manager:
            manager.filter.return_value = queryset
            result = await batch_load_executions(["coop-1"])

        manager.filter.assert_called_once_with(coop_id__in=["coop-1"])
        queryset.select_related.assert_called_once_with("zk_receipt")
        queryset.select_related.return_value.order_by.assert_called_once_with("-created_at")
        self.assertEqual(len(result), 1)
        self.assertEqual(len(result[0]), 10)
        self.assertEqual(
            [execution.thread_id for execution in result[0]],
            [f"thread-{index}" for index in range(10)],
        )


if __name__ == "__main__":
    unittest.main()
