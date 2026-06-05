import json

from fastapi import APIRouter, Depends, HTTPException, Path, Body
from typing import Annotated

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.dashboards import Dashboard
from sqlmodel import Session as DBSession

from sqlmodel import Session as DBSession

from ..models import (
    DashboardState,
    DashboardCreateResponse,
    GenerateDashboardRequest,
)
from ..dependencies import get_obo_ws, get_session, get_user_id
from ..services import db_service

router = APIRouter()


@router.post("/dashboards", response_model=DashboardCreateResponse, operation_id="createDashboard")
def create_dashboard(
    request: Annotated[GenerateDashboardRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    db_session: Annotated[DBSession, Depends(get_session)],
    user_id: Annotated[str, Depends(get_user_id)],
):
    """Create a new dashboard with AI"""
    session_id = request.session_id
    if not session_id:
        raise HTTPException(status_code=400, detail="Must use /api/generate flow first. No valid session found.")

    conv_session = db_service.get_conversation_session(db_session, session_id)
    if not conv_session:
        raise HTTPException(status_code=400, detail="Must use /api/generate flow first. No valid session found.")

    if conv_session.status != "confirmed":
        raise HTTPException(status_code=400, detail="Session not confirmed. Use /api/generate/{session_id}/confirm first.")

    if not conv_session.proposed_config:
        raise HTTPException(status_code=400, detail="No proposed configuration in session")

    try:
        config = conv_session.proposed_config
        dashboard_name = config.get("dashboard_name", "AI Generated Dashboard")

        dashboard = obo_ws.lakeview.create(
            dashboard=Dashboard(
                display_name=dashboard_name,
                serialized_dashboard=json.dumps(config.get("dashboard_config", {})),
                parent_path="/Shared",
            ),
        )
        obo_ws.lakeview.publish(dashboard.dashboard_id)

        workspace_url = obo_ws.config.host
        embed_url = f"{workspace_url}/embed/dashboardsv3/{dashboard.dashboard_id}"
        dashboard_url = f"{workspace_url}/dashboardsv3/{dashboard.dashboard_id}"


        db_service.get_or_create_dashboard_state(
            session=db_session,
            dashboard_id=dashboard.dashboard_id,
            user_id=user_id,
            name=dashboard_name,
            embed_url=embed_url,
            dashboard_url=dashboard_url,
        )
        db_service.update_conversation_session(
            session=db_session,
            session_id=session_id,
            dashboard_id=dashboard.dashboard_id,
        )

        messages = db_service.get_session_messages(db_session, session_id)
        latest_reasoning = next((m.reasoning for m in reversed(messages) if m.reasoning), None)

        return DashboardCreateResponse(
            dashboard_id=dashboard.dashboard_id,
            name=dashboard_name,
            embed_url=embed_url,
            dashboard_url=dashboard_url,
            widgets_created=config.get("widgets_created", []),
            reasoning=latest_reasoning,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create dashboard: {str(e)}")


@router.get("/dashboards/{dashboard_id}", response_model=DashboardState, operation_id="getDashboard")
def get_dashboard(
    dashboard_id: Annotated[str, Path(description="Dashboard ID")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    db_session: Annotated[DBSession, Depends(get_session)],
    user_id: Annotated[str, Depends(get_user_id)],
):
    """Get dashboard details and embed URL"""
    try:
        dashboard = obo_ws.lakeview.get(dashboard_id)

        workspace_url = obo_ws.config.host
        embed_url = f"{workspace_url}/embed/dashboardsv3/{dashboard_id}"
        dashboard_url = f"{workspace_url}/dashboardsv3/{dashboard_id}"

        genie_enabled = False
        ui_settings = None
        serialized_config = None

        if dashboard.serialized_dashboard:
            try:
                serialized_config = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
                genie_space = serialized_config.get("uiSettings", {}).get("genieSpace", {})
                genie_enabled = genie_space.get("isEnabled", False) or genie_space.get("enablementMode") == "ENABLED"
                ui_settings = serialized_config.get("uiSettings")
            except Exception:
                pass


        dashboard_name = dashboard.display_name or "Untitled Dashboard"

        db_service.get_or_create_dashboard_state(
            session=db_session,
            dashboard_id=dashboard_id,
            user_id=user_id,
            name=dashboard_name,
            embed_url=embed_url,
            dashboard_url=dashboard_url,
            genie_enabled=genie_enabled,
            ui_settings=ui_settings,
            serialized_config=serialized_config,
        )

        return DashboardState(
            dashboard_id=dashboard_id,
            name=dashboard_name,
            embed_url=embed_url,
            dashboard_url=dashboard_url,
            genie_enabled=genie_enabled,
            serialized_config=serialized_config,
        )
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Dashboard not found: {str(e)}")


@router.delete("/dashboards/{dashboard_id}", operation_id="deleteDashboard")
def delete_dashboard(
    dashboard_id: Annotated[str, Path(description="Dashboard ID")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Delete a dashboard"""
    try:
        obo_ws.lakeview.trash(dashboard_id)
        return {"success": True, "message": f"Dashboard {dashboard_id} deleted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete dashboard: {str(e)}")
