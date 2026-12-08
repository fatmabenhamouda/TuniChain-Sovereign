"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

import asyncio
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

BACKEND_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_ROOT))
os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "tunisovereign_config.settings",
)

import django

django.setup()

from tunisovereign_core.schema_graphql import schema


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


if __name__ == "__main__":
    unittest.main()
