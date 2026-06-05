import os

from databricks.sdk import WorkspaceClient
from databricks.sdk.service import iam
from fastapi import Request
from openai import OpenAI
from typing import Generator
from sqlmodel import Session
from .runtime import rt
from .logger import logger


def get_workspace_client() -> WorkspaceClient:
    """Shared WorkspaceClient.

    Authenticates as the app's service principal via the OAuth credentials Databricks
    Apps inject automatically (no PAT). The SP's Unity Catalog grants determine what
    data the app can read; grant it access to the catalogs your users should see.

    (True on-behalf-of-user auth isn't used: the app relies on Unity Catalog REST APIs
    that require a `unity-catalog` user-API scope which apps cannot currently request,
    so a single service-principal identity is the reliable model.)
    """
    return rt.ws


# Routes were written against an OBO-style dependency; keep the name as the SP client.
get_obo_ws = get_workspace_client


# =============================================================================
# User context — identity of the signed-in business user (NOT the service principal)
# =============================================================================
# Data/compute run as the SP, but app state (profile, conversation sessions, dashboards,
# preferences) should belong to the actual signed-in user. Databricks Apps forward the
# user's identity in request headers (and an access token); we use those here. None of
# this needs Unity Catalog scopes.

def get_user_id(request: Request) -> str:
    """Stable identifier for the signed-in user, for ownership of app state."""
    return (
        request.headers.get("X-Forwarded-Email")
        or request.headers.get("X-Forwarded-Preferred-Username")
        or request.headers.get("X-Forwarded-User")
        or rt.ws.current_user.me().user_name  # local dev / no forwarded identity
    )


def get_current_user(request: Request) -> iam.User:
    """The signed-in user's profile.

    Prefers the user's own forwarded token (`current_user.me()` only needs the default
    `iam.current-user:read` scope), then falls back to the forwarded identity headers,
    and finally to the service principal (local dev). Never shows the SP when a real
    user identity is available.
    """
    token = request.headers.get("X-Forwarded-Access-Token")
    if token:
        try:
            host = os.environ.get("DATABRICKS_HOST") or rt.ws_sp.config.host
            user_ws = WorkspaceClient(host=host, token=token, auth_type="pat")
            return user_ws.current_user.me()
        except Exception:  # noqa: BLE001 - fall back to header-derived identity
            logger.warning("OBO current_user.me() failed; deriving identity from headers")

    email = request.headers.get("X-Forwarded-Email")
    username = request.headers.get("X-Forwarded-Preferred-Username") or email
    if email or username:
        return iam.User(user_name=email or username, display_name=username or email)

    return rt.ws.current_user.me()


def get_llm_client() -> OpenAI:
    """
    Returns the OpenAI-compatible LLM client for Databricks foundation models.
    
    This client can be used to call models like databricks-claude-sonnet-4.

    Example usage:
    @api.get("/generate/")
    async def generate(llm: Annotated[OpenAI, Depends(get_llm_client)]):
        response = llm.chat.completions.create(...)
        ...
    """
    return rt.llm_client


def get_session() -> Generator[Session, None, None]:
    """
    Returns a SQLModel session.
    """
    with rt.get_session() as session:
        yield session
