import json
import time

from fastapi import APIRouter, Depends, HTTPException, Path, Body
from typing import Annotated

from databricks.sdk import WorkspaceClient

from ..dependencies import get_obo_ws

router = APIRouter()


@router.patch("/dashboards/{dashboard_id}/genie", operation_id="toggleGenie")
def toggle_genie(
    dashboard_id: Annotated[str, Path(description="Dashboard ID")],
    enabled: Annotated[bool, Body(embed=True, description="Enable or disable Genie")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Toggle Genie on/off for a dashboard"""
    try:
        dashboard = obo_ws.lakeview.get(dashboard_id)
        serialized = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard

        if "uiSettings" not in serialized:
            serialized["uiSettings"] = {}

        serialized["uiSettings"]["genieSpace"] = {
            "isEnabled": enabled,
            "enablementMode": "ENABLED" if enabled else "DISABLED",
        }

        dashboard.serialized_dashboard = json.dumps(serialized)
        obo_ws.lakeview.update(
            dashboard_id=dashboard_id,
            dashboard=dashboard,
        )
        obo_ws.lakeview.publish(dashboard_id)

        workspace_url = obo_ws.config.host
        embed_url = f"{workspace_url}/embed/dashboardsv3/{dashboard_id}?_refresh={int(time.time() * 1000)}"

        return {"success": True, "genie_enabled": enabled, "embed_url": embed_url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to toggle Genie: {str(e)}")
