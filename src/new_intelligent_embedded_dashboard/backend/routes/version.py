from fastapi import APIRouter, Depends
from typing import Annotated

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.iam import User as UserOut

from ..models import VersionOut
from ..dependencies import get_obo_ws

router = APIRouter()


@router.get("/version", response_model=VersionOut, operation_id="version")
async def version():
    """Get API version"""
    return VersionOut.from_metadata()


@router.get("/current-user", response_model=UserOut, operation_id="currentUser")
def me(obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)]):
    """Get current authenticated user"""
    return obo_ws.current_user.me()
