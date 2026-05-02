from fastapi import APIRouter, Depends, Body
from typing import Annotated

from databricks.sdk import WorkspaceClient

from ..models import UserPreference, DashboardState
from ..dependencies import get_obo_ws

router = APIRouter()

# In-memory stores (will be replaced with Lakebase)
_user_preferences: dict[str, UserPreference] = {}
_dashboard_states: dict[str, list[DashboardState]] = {}


@router.get("/preferences", response_model=UserPreference, operation_id="getPreferences")
def get_preferences(obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)]):
    """Get user preferences"""
    user = obo_ws.current_user.me()
    user_id = user.user_name

    if user_id in _user_preferences:
        return _user_preferences[user_id]

    return UserPreference(user_id=user_id)


@router.put("/preferences", response_model=UserPreference, operation_id="updatePreferences")
def update_preferences(
    prefs: Annotated[UserPreference, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Update user preferences"""
    user = obo_ws.current_user.me()
    user_id = user.user_name

    prefs.user_id = user_id
    _user_preferences[user_id] = prefs

    return prefs


@router.get("/states", response_model=list[DashboardState], operation_id="getSavedStates")
def get_saved_states(obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)]):
    """Get saved dashboard states for user"""
    user = obo_ws.current_user.me()
    user_id = user.user_name

    return _dashboard_states.get(user_id, [])
