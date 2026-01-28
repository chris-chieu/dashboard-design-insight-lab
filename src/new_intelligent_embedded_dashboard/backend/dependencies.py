from databricks.sdk import WorkspaceClient
from openai import OpenAI
from typing import Generator
from sqlmodel import Session
from .runtime import rt


def get_workspace_client() -> WorkspaceClient:
    """
    Returns the shared Databricks WorkspaceClient from runtime.
    
    This is the classic approach - one PAT-based client for all operations,
    matching how intelligent-embedded-dashboard works.

    Example usage:
    @api.get("/items/")
    async def read_items(ws: Annotated[WorkspaceClient, Depends(get_workspace_client)]):
        # do something with ws
        ...
    """
    return rt.ws


# Alias for backward compatibility with existing code using get_obo_ws
get_obo_ws = get_workspace_client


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
