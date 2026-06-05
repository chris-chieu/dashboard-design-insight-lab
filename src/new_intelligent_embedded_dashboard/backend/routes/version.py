from fastapi import APIRouter, Depends
from typing import Annotated

from databricks.sdk.service.iam import User as UserOut

from ..models import VersionOut
from ..dependencies import get_current_user

router = APIRouter()


@router.get("/version", response_model=VersionOut, operation_id="version")
async def version():
    """Get API version"""
    return VersionOut.from_metadata()


@router.get("/current-user", response_model=UserOut, operation_id="currentUser")
def me(user: Annotated[UserOut, Depends(get_current_user)]):
    """Get the signed-in user (the business user, not the app's service principal)."""
    return user
