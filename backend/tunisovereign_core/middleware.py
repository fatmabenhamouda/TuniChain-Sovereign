"""JWT authentication for Channels WebSocket connections."""

from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from .models import StakeholderUser


@database_sync_to_async
def _get_active_user(user_id):
    return StakeholderUser.objects.filter(pk=user_id, is_active=True).first()


class JWTAuthMiddleware:
    """Authenticate a WebSocket with `?token=<JWT access token>`."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        query = parse_qs(scope.get("query_string", b"").decode("utf-8"))
        raw_token = (query.get("token") or [""])[0]
        user = AnonymousUser()
        if raw_token:
            try:
                token = AccessToken(raw_token)
                user = await _get_active_user(token.get("user_id")) or user
            except (TokenError, TypeError, ValueError):
                pass
        scope["user"] = user
        return await self.inner(scope, receive, send)
