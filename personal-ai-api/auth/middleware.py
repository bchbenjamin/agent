"""Authentication dependencies for Personal AI API."""

from typing import Callable, Set

from fastapi import HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from control_plane.authentication.tokens import TokenManager
from .oauth_introspection import OAuthIntrospectionUnavailable, introspect_oauth_token
from control_plane.authorization.scopes import ScopeValidator

token_manager = TokenManager()
RESOURCE_METADATA = 'https://relay-gcp.bchbenjamin.in/.well-known/oauth-protected-resource/pi/mcp/mcp'
BEARER_CHALLENGE = f'Bearer resource_metadata=\"{RESOURCE_METADATA}\"'
security = HTTPBearer(auto_error=False)


def get_current_client(
    credentials: HTTPAuthorizationCredentials | None = Security(security),
) -> dict:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required",
            headers={"WWW-Authenticate": BEARER_CHALLENGE},
        )
    token = credentials.credentials
    meta = token_manager.verify_token(token)
    if meta:
        return meta
    try:
        meta = introspect_oauth_token(token)
    except OAuthIntrospectionUnavailable:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="OAuth authorization service unavailable") from None
    if not meta:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Bearer token",
            headers={"WWW-Authenticate": BEARER_CHALLENGE},
        )
    return meta


def require_scope(required_scope: str) -> Callable:
    def scope_checker(client: dict = Security(get_current_client)) -> dict:
        scopes: Set[str] = client.get("scopes", set())
        if not ScopeValidator.has_scope(scopes, required_scope):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation requires permission scope: {required_scope}",
            )
        return client

    return scope_checker
