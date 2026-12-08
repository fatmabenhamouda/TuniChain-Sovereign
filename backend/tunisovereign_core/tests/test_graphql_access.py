import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPOSITORY_ROOT / "backend"))

import os
from unittest.mock import patch

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tunisovereign_config.settings")

import django
django.setup()

from tunisovereign_core.schema_graphql import schema
from django.http import HttpResponse
from django.test import RequestFactory
from rest_framework.exceptions import AuthenticationFailed
from tunisovereign_config.urls import JWTAsyncGraphQLView


class GraphQLAuthorizationTests(unittest.IsolatedAsyncioTestCase):
    async def query_as(self, user):
        request = SimpleNamespace(user=user)
        return await schema.execute(
            "{ governorateCooperatives { name } }",
            context_value=SimpleNamespace(request=request),
        )

    async def test_anonymous_user_cannot_query_cooperatives(self):
        result = await self.query_as(SimpleNamespace(is_authenticated=False))

        self.assertIsNotNone(result.errors)
        self.assertIn("Authentication is required", str(result.errors))

    async def test_agent_service_role_cannot_query_cooperatives(self):
        result = await self.query_as(
            SimpleNamespace(is_authenticated=True, role="AGENT_SERVICE")
        )

        self.assertIsNotNone(result.errors)
        self.assertIn("This account role cannot query cooperatives", str(result.errors))

    async def test_graphql_view_sets_user_from_a_valid_bearer_token(self):
        request = RequestFactory().get(
            "/graphql/", HTTP_AUTHORIZATION="Bearer test-token"
        )
        user = SimpleNamespace(is_authenticated=True, role="NATIONAL_ADMIN")
        view = JWTAsyncGraphQLView(schema=schema)

        with patch(
            "tunisovereign_config.urls.JWTAuthentication.authenticate",
            return_value=(user, object()),
        ):
            context = await view.get_context(request, HttpResponse())

        self.assertIs(context.request.user, user)

    async def test_graphql_view_treats_an_invalid_bearer_token_as_anonymous(self):
        request = RequestFactory().get(
            "/graphql/", HTTP_AUTHORIZATION="Bearer invalid-token"
        )
        view = JWTAsyncGraphQLView(schema=schema)

        with patch(
            "tunisovereign_config.urls.JWTAuthentication.authenticate",
            side_effect=AuthenticationFailed("Invalid token"),
        ):
            context = await view.get_context(request, HttpResponse())

        self.assertFalse(context.request.user.is_authenticated)


if __name__ == "__main__":
    unittest.main()
