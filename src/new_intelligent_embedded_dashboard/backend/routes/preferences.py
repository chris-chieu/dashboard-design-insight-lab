from fastapi import APIRouter, Depends, Body
from typing import Annotated

from sqlmodel import Session as DBSession

from ..models import UserPreference, DashboardState
from ..dependencies import get_user_id, get_session
from ..services import db_service

router = APIRouter()

# Fields persisted on the UserPreferenceTable / exposed via the UserPreference model.
_PREF_FIELDS = (
    "default_theme",
    "default_catalog",
    "default_schema",
    "preferred_font_family",
    "sidebar_collapsed",
    "recent_dashboards",
    "recent_tables",
)


def _to_model(row) -> UserPreference:
    return UserPreference(
        user_id=row.user_id,
        default_theme=row.default_theme,
        default_catalog=row.default_catalog,
        default_schema=row.default_schema,
        preferred_font_family=row.preferred_font_family,
        sidebar_collapsed=row.sidebar_collapsed,
        recent_dashboards=row.recent_dashboards or [],
        recent_tables=row.recent_tables or [],
    )


@router.get("/preferences", response_model=UserPreference, operation_id="getPreferences")
def get_preferences(
    user_id: Annotated[str, Depends(get_user_id)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Get the signed-in user's preferences (persisted in Lakebase)."""
    row = db_service.get_or_create_user_preferences(db_session, user_id)
    return _to_model(row)


@router.put("/preferences", response_model=UserPreference, operation_id="updatePreferences")
def update_preferences(
    prefs: Annotated[UserPreference, Body()],
    user_id: Annotated[str, Depends(get_user_id)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Persist the signed-in user's preferences to Lakebase."""
    updates = {f: getattr(prefs, f) for f in _PREF_FIELDS}
    row = db_service.update_user_preferences(db_session, user_id, **updates)
    return _to_model(row)


@router.get("/states", response_model=list[DashboardState], operation_id="getSavedStates")
def get_saved_states(
    user_id: Annotated[str, Depends(get_user_id)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Get the user's saved dashboards (persisted in Lakebase)."""
    states = db_service.get_user_dashboards(db_session, user_id)
    return [
        DashboardState(
            dashboard_id=s.dashboard_id,
            name=s.name,
            embed_url=s.embed_url,
            dashboard_url=s.dashboard_url,
            genie_enabled=s.genie_enabled,
        )
        for s in states
    ]
