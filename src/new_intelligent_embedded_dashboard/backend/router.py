"""
FastAPI Router for Intelligent Embedded Dashboard

Implements routes for:
- Tables: listing, permissions, metadata
- Dashboards: CRUD, Genie toggle, infusion, metrics discovery
- Preferences and States: user settings persistence
- Generate flow: AI dashboard generation with confirm/refine
- Infusion flow: design infusion with confirm/refine
- Modify flow: dashboard modification with confirm/refine
- Conversations: session history
"""

from typing import Annotated
import json
import os
import time
import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.iam import User as UserOut
from databricks.sdk.service.sql import StatementState

from .models import (
    VersionOut,
    TableInfo,
    TableMetadata,
    ColumnInfo,
    PermissionCheckResponse,
    TableListResponse,
    DashboardState,
    DashboardCreateResponse,
    UserPreference,
    ConversationSession,
    ConversationMessage,
    ConversationRole,
    ContextType,
    SessionStatus,
    AgentResponse,
    WidgetSuggestion,
    GenerateDashboardRequest,
    RefineRequest,
    ConfirmRequest,
    InfusionRequest,
    InfusionResponse,
    DesignExtraction,
    MetricsDiscoveryResult,
    WidgetDefinition,
    MetricInsight,
    WidgetType,
    ContextTraceEntry,
)
from .dependencies import get_obo_ws, get_llm_client, get_session
from .config import conf
from .services.metrics_discovery import analyze_dashboard_metrics
from .services import db_service
from sqlmodel import Session as DBSession
from .services.design_infusion import (
    extract_design_from_image,
    generate_design_from_prompt,
    generate_design_with_analysis,
    refine_design_from_feedback,
)
from .services.table_inspector import get_table_columns

# Feature flag for LangGraph-based modification
USE_LANGGRAPH_MODIFICATION = os.getenv("USE_LANGGRAPH_MODIFICATION", "false").lower() == "true"

if USE_LANGGRAPH_MODIFICATION:
    from .services.dashboard_modification import (
        analyze_modification_request,
        refine_modification_request,
        confirm_modification as langgraph_confirm_modification,
    )
else:
    from .services.dashboard_modification_legacy import (
        analyze_modification_request,
        refine_modification_request,
        apply_modifications,
    )

api = APIRouter(prefix=conf.api_prefix)

# In-memory session stores (will be replaced with Lakebase in context-memory step)
_sessions: dict[str, ConversationSession] = {}
_user_preferences: dict[str, UserPreference] = {}
_dashboard_states: dict[str, list[DashboardState]] = {}


# =============================================================================
# Version and User Routes
# =============================================================================


@api.get("/version", response_model=VersionOut, operation_id="version")
async def version():
    """Get API version"""
    return VersionOut.from_metadata()


@api.get("/current-user", response_model=UserOut, operation_id="currentUser")
def me(obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)]):
    """Get current authenticated user"""
    return obo_ws.current_user.me()


# =============================================================================
# Table Routes
# =============================================================================


@api.get("/tables", response_model=TableListResponse, operation_id="listTables")
def list_tables(
    catalog: Annotated[str, Query(description="Unity Catalog name")],
    schema: Annotated[str, Query(description="Schema name")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """List all tables in a catalog/schema"""
    try:
        tables = []
        for table in obo_ws.tables.list(catalog_name=catalog, schema_name=schema):
            # Map table type to friendly name
            table_type = str(table.table_type).upper() if table.table_type else "UNKNOWN"
            
            tables.append(
                TableInfo(
                    catalog=table.catalog_name,
                    schema=table.schema_name,
                    table=table.name,
                    table_type=table_type,
                    user_has_permission=True,  # Will be checked separately
                )
            )
        
        return TableListResponse(tables=sorted(tables, key=lambda t: t.table), catalog=catalog, schema=schema)
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list tables: {str(e)}")


@api.get(
    "/tables/{catalog}/{schema}/{table}/permissions",
    response_model=PermissionCheckResponse,
    operation_id="checkTablePermission",
)
def check_table_permission(
    catalog: Annotated[str, Path(description="Catalog name")],
    schema: Annotated[str, Path(description="Schema name")],
    table: Annotated[str, Path(description="Table name")],
    warehouse_id: Annotated[str, Query(description="SQL Warehouse ID")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Check if user has permission to access a table"""
    full_table_name = f"{catalog}.{schema}.{table}"
    
    try:
        # Get table info to check if it's a metric view
        table_info = obo_ws.tables.get(full_name=full_table_name)
        
        # Check for metric view by looking at column metadata
        is_metric_view = False
        test_query = f"SELECT * FROM `{catalog}`.`{schema}`.`{table}` LIMIT 1"
        
        if table_info.columns:
            for col in table_info.columns:
                if hasattr(col, "type_json") and col.type_json:
                    try:
                        type_data = json.loads(col.type_json) if isinstance(col.type_json, str) else col.type_json
                        metadata = type_data.get("metadata", {})
                        if metadata.get("metric_view.type") == "measure":
                            is_metric_view = True
                            break
                    except Exception:
                        pass
        
        # For metric views, build a proper query with MEASURE()
        if is_metric_view and table_info.columns:
            first_dimension = None
            first_measure = None
            
            for col in table_info.columns:
                is_measure = False
                if hasattr(col, "type_json") and col.type_json:
                    try:
                        type_data = json.loads(col.type_json) if isinstance(col.type_json, str) else col.type_json
                        metadata = type_data.get("metadata", {})
                        is_measure = metadata.get("metric_view.type") == "measure"
                    except Exception:
                        pass
                
                if is_measure and not first_measure:
                    first_measure = col.name
                elif not is_measure and not first_dimension:
                    first_dimension = col.name
                
                if first_measure and first_dimension:
                    break
            
            if first_measure and first_dimension:
                test_query = f"SELECT {first_dimension}, MEASURE({first_measure}) FROM `{catalog}`.`{schema}`.`{table}` GROUP BY {first_dimension} LIMIT 1"
            elif first_measure:
                test_query = f"SELECT MEASURE({first_measure}) FROM `{catalog}`.`{schema}`.`{table}` LIMIT 1"
        
        # Execute test query
        response = obo_ws.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=test_query,
            wait_timeout="30s",
        )
        
        if response.status and response.status.state == StatementState.FAILED:
            error_msg = str(response.status.error) if response.status.error else "Unknown error"
            return PermissionCheckResponse(
                has_permission=False,
                table_name=full_table_name,
                error_message=error_msg,
            )
        
        return PermissionCheckResponse(has_permission=True, table_name=full_table_name)
    
    except Exception as e:
        error_msg = str(e)
        has_permission = "INSUFFICIENT_PERMISSIONS" not in error_msg and "does not have" not in error_msg.lower()
        
        return PermissionCheckResponse(
            has_permission=has_permission,
            table_name=full_table_name,
            error_message=error_msg if not has_permission else None,
        )


@api.get(
    "/tables/{catalog}/{schema}/{table}/metadata",
    response_model=TableMetadata,
    operation_id="getTableMetadata",
)
def get_table_metadata(
    catalog: Annotated[str, Path(description="Catalog name")],
    schema: Annotated[str, Path(description="Schema name")],
    table: Annotated[str, Path(description="Table name")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Get detailed table metadata including columns"""
    full_table_name = f"{catalog}.{schema}.{table}"
    
    try:
        table_info = obo_ws.tables.get(full_name=full_table_name)
        
        # Extract table comment
        table_description = table_info.comment if hasattr(table_info, "comment") and table_info.comment else None
        
        # Check if this is a metric view and extract columns
        is_metric_view = False
        columns = []
        
        if table_info.columns:
            for col in table_info.columns:
                col_type = col.type_name if hasattr(col, "type_name") else col.type_text
                
                # Check type_json metadata for metric_view.type
                is_measure = False
                if hasattr(col, "type_json") and col.type_json:
                    try:
                        type_data = json.loads(col.type_json) if isinstance(col.type_json, str) else col.type_json
                        metadata = type_data.get("metadata", {})
                        metric_view_type = metadata.get("metric_view.type", "")
                        
                        if metric_view_type == "measure":
                            is_measure = True
                            is_metric_view = True
                    except Exception:
                        pass
                
                columns.append(
                    ColumnInfo(
                        name=col.name,
                        data_type=col_type if col_type and col_type != "NONE" else ("MEASURE" if is_measure else "STRING"),
                        comment=col.comment if hasattr(col, "comment") and col.comment else None,
                        is_measure=is_measure,
                    )
                )
        
        return TableMetadata(
            catalog=catalog,
            schema=schema,
            table=table,
            table_description=table_description,
            columns=columns,
            is_metric_view=is_metric_view,
        )
    
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Table not found: {str(e)}")


# =============================================================================
# Dashboard Routes
# =============================================================================


@api.post("/dashboards", response_model=DashboardCreateResponse, operation_id="createDashboard")
def create_dashboard(
    request: Annotated[GenerateDashboardRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Create a new dashboard with AI"""
    # This endpoint creates a dashboard directly without the confirm/refine flow
    # For the full flow, use /api/generate instead
    
    session_id = request.session_id
    if not session_id or session_id not in _sessions:
        raise HTTPException(status_code=400, detail="Must use /api/generate flow first. No valid session found.")
    
    session = _sessions[session_id]
    if session.status != SessionStatus.CONFIRMED:
        raise HTTPException(status_code=400, detail="Session not confirmed. Use /api/generate/{session_id}/confirm first.")
    
    if not session.proposed_config:
        raise HTTPException(status_code=400, detail="No proposed configuration in session")
    
    # Create dashboard using Lakeview API
    try:
        config = session.proposed_config
        dashboard_name = config.get("dashboard_name", "AI Generated Dashboard")
        
        dashboard = obo_ws.lakeview.create(
            display_name=dashboard_name,
            serialized_dashboard=json.dumps(config.get("dashboard_config", {})),
            parent_path="/Shared",
        )
        
        # Publish the dashboard
        obo_ws.lakeview.publish(dashboard.dashboard_id)
        
        # Get embed URL
        workspace_url = obo_ws.config.host
        embed_url = f"{workspace_url}/embed/dashboardsv3/{dashboard.dashboard_id}"
        dashboard_url = f"{workspace_url}/dashboardsv3/{dashboard.dashboard_id}"
        
        # Update session
        session.dashboard_id = dashboard.dashboard_id
        session.updated_at = datetime.utcnow()
        
        return DashboardCreateResponse(
            dashboard_id=dashboard.dashboard_id,
            name=dashboard_name,
            embed_url=embed_url,
            dashboard_url=dashboard_url,
            widgets_created=config.get("widgets_created", []),
            reasoning=session.messages[-1].reasoning if session.messages else None,
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create dashboard: {str(e)}")


@api.get("/dashboards/{dashboard_id}", response_model=DashboardState, operation_id="getDashboard")
def get_dashboard(
    dashboard_id: Annotated[str, Path(description="Dashboard ID")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Get dashboard details and embed URL"""
    try:
        dashboard = obo_ws.lakeview.get(dashboard_id)
        
        workspace_url = obo_ws.config.host
        embed_url = f"{workspace_url}/embed/dashboardsv3/{dashboard_id}"
        dashboard_url = f"{workspace_url}/dashboardsv3/{dashboard_id}"
        
        # Parse serialized dashboard for Genie settings
        genie_enabled = False
        ui_settings = None
        serialized_config = None
        
        if dashboard.serialized_dashboard:
            try:
                serialized_config = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
                genie_space = serialized_config.get("uiSettings", {}).get("genieSpace", {})
                # Check both isEnabled boolean and enablementMode string for compatibility
                genie_enabled = genie_space.get("isEnabled", False) or genie_space.get("enablementMode") == "ENABLED"
                ui_settings = serialized_config.get("uiSettings")
            except Exception:
                pass
        
        # Ensure dashboard is tracked in our database for foreign key relationships
        # This allows conversation sessions to reference this dashboard
        user_id = obo_ws.current_user.me().user_name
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


@api.delete("/dashboards/{dashboard_id}", operation_id="deleteDashboard")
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


@api.patch("/dashboards/{dashboard_id}/genie", operation_id="toggleGenie")
def toggle_genie(
    dashboard_id: Annotated[str, Path(description="Dashboard ID")],
    enabled: Annotated[bool, Body(embed=True, description="Enable or disable Genie")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Toggle Genie on/off for a dashboard"""
    try:
        # Get current dashboard (includes etag for optimistic concurrency)
        dashboard = obo_ws.lakeview.get(dashboard_id)
        
        # Parse and update config
        serialized = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
        
        if "uiSettings" not in serialized:
            serialized["uiSettings"] = {}
        
        serialized["uiSettings"]["genieSpace"] = {
            "isEnabled": enabled,
            "enablementMode": "ENABLED" if enabled else "DISABLED",
        }
        
        # Update dashboard - modify the dashboard object and pass it to update
        # SDK >=0.74 expects a dashboard object, not serialized_dashboard string
        dashboard.serialized_dashboard = json.dumps(serialized)
        obo_ws.lakeview.update(
            dashboard_id=dashboard_id,
            dashboard=dashboard,
        )
        
        # Republish
        obo_ws.lakeview.publish(dashboard_id)
        
        # Return new embed URL with cache-busting to force iframe refresh
        workspace_url = obo_ws.config.host
        embed_url = f"{workspace_url}/embed/dashboardsv3/{dashboard_id}?_refresh={int(time.time() * 1000)}"
        
        return {"success": True, "genie_enabled": enabled, "embed_url": embed_url}
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to toggle Genie: {str(e)}")


@api.post("/dashboards/{dashboard_id}/infusion", response_model=InfusionResponse, operation_id="applyInfusion")
def apply_infusion(
    dashboard_id: Annotated[str, Path(description="Dashboard ID")],
    request: Annotated[InfusionRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Apply design infusion directly to a dashboard (without confirm/refine flow)"""
    # For the full flow with reasoning, use /api/infusion/preview instead
    
    # This is a simplified version that applies infusion directly
    # Full implementation should use LLM to extract design from image/prompt
    
    session_id = str(uuid.uuid4())
    
    try:
        # Get current dashboard
        dashboard = obo_ws.lakeview.get(dashboard_id)
        serialized = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
        
        # For now, return a placeholder - full implementation needs LLM
        design = DesignExtraction(
            canvas_background_color="#FAFAFB",
            widget_background_color="#FFFFFF",
            widget_border_color="#E0E0E0",
            font_color="#11171C",
            visualization_colors=["#077A9D", "#FFAB00", "#00A972", "#FF3621", "#8BCAE7"],
            font_family="Arial",
        )
        
        ui_settings = {
            "theme": {
                "canvasBackgroundColor": {"light": design.canvas_background_color, "dark": "#1F272D"},
                "widgetBackgroundColor": {"light": design.widget_background_color, "dark": "#11171C"},
                "widgetBorderColor": {"light": design.widget_border_color},
                "fontColor": {"light": design.font_color, "dark": "#E8ECF0"},
                "selectionColor": {"light": "#2272B4", "dark": "#8ACAFF"},
                "visualizationColors": design.visualization_colors,
                "widgetHeaderAlignment": "LEFT",
                "fontFamily": design.font_family,
            },
            "genieSpace": {"isEnabled": False, "enablementMode": "DISABLED"},
            "applyModeEnabled": False,
        }
        
        return InfusionResponse(
            session_id=session_id,
            design=design,
            reasoning="Design extracted from provided input. Use /api/infusion/preview for full AI reasoning flow.",
            ui_settings=ui_settings,
            requires_confirmation=True,
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to apply infusion: {str(e)}")


@api.get(
    "/dashboards/{dashboard_id}/metrics-discovery",
    response_model=MetricsDiscoveryResult,
    operation_id="discoverMetrics",
)
def discover_metrics(
    dashboard_id: Annotated[str, Path(description="Dashboard ID")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
):
    """Analyze dashboard widgets and return metrics insights using LLM"""
    try:
        dashboard = obo_ws.lakeview.get(dashboard_id)
        serialized = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
        
        # Extract widgets from pages for widget_definitions
        pages = serialized.get("pages", [])
        widget_definitions = []
        total_widgets = 0
        
        widget_type_map = {
            "counter": WidgetType.COUNTER,
            "bar": WidgetType.BAR_CHART,
            "line": WidgetType.LINE_CHART,
            "pie": WidgetType.PIE_CHART,
            "table": WidgetType.TABLE,
            "filter": WidgetType.FILTER,
            "pivot": WidgetType.PIVOT,
            "text": WidgetType.TEXT,
        }
        
        for page in pages:
            page_name = page.get("displayName", "Page")
            layout = page.get("layout", [])
            
            for layout_item in layout:
                widget = layout_item.get("widget", {})
                total_widgets += 1
                
                # Extract widget spec
                spec = widget.get("spec", {})
                widget_type_raw = spec.get("widgetType", "unknown")
                frame = spec.get("frame", {})
                encodings = spec.get("encodings", {})
                
                widget_type = widget_type_map.get(widget_type_raw, WidgetType.UNKNOWN)
                
                widget_def = WidgetDefinition(
                    title=frame.get("title", f"{widget_type_raw} Widget"),
                    widget_type=widget_type,
                    page=page_name,
                    x_field=encodings.get("x", {}).get("fieldName"),
                    y_field=encodings.get("y", {}).get("fieldName"),
                    value_field=encodings.get("value", {}).get("fieldName"),
                    color_field=encodings.get("color", {}).get("fieldName"),
                )
                widget_definitions.append(widget_def)
        
        # Call LLM-powered metrics analysis service
        analysis_result, analysis_text = analyze_dashboard_metrics(serialized, llm_client)
        
        # Parse LLM insights into structured MetricInsight objects
        insights = []
        if analysis_result and analysis_result.get("success"):
            # Parse the analysis_text to extract insights per widget
            # The LLM returns markdown with ### [Widget Title] sections
            if analysis_text:
                sections = analysis_text.split("###")
                for section in sections[1:]:  # Skip intro before first ###
                    if not section.strip():
                        continue
                    
                    lines = section.strip().split("\n")
                    if not lines:
                        continue
                    
                    widget_title = lines[0].strip()
                    
                    # Extract metric, calculation, and insight from the section
                    metric_desc = ""
                    calc_explanation = ""
                    business_insight = ""
                    
                    current_field = None
                    for line in lines[1:]:
                        line = line.strip()
                        if line.startswith("**Metric:**"):
                            current_field = "metric"
                            metric_desc = line.replace("**Metric:**", "").strip()
                        elif line.startswith("**Calculation:**"):
                            current_field = "calc"
                            calc_explanation = line.replace("**Calculation:**", "").strip()
                        elif line.startswith("**Business Insight:**"):
                            current_field = "insight"
                            business_insight = line.replace("**Business Insight:**", "").strip()
                        elif line and not line.startswith("---"):
                            # Continue appending to current field
                            if current_field == "metric" and not metric_desc:
                                metric_desc = line
                            elif current_field == "calc" and not calc_explanation:
                                calc_explanation = line
                            elif current_field == "insight" and not business_insight:
                                business_insight = line
                    
                    if widget_title and (metric_desc or business_insight):
                        insights.append(MetricInsight(
                            widget_title=widget_title,
                            metric_description=metric_desc or "Metric from dashboard widget",
                            calculation_explanation=calc_explanation or "Based on configured aggregations",
                            business_insight=business_insight or "Provides analytical insights",
                        ))
        
        # Fallback: if no insights parsed, create basic ones
        if not insights:
            for wd in widget_definitions:
                if wd.widget_type in [WidgetType.COUNTER, WidgetType.BAR_CHART, WidgetType.LINE_CHART, WidgetType.PIE_CHART]:
                    insights.append(MetricInsight(
                        widget_title=wd.title,
                        metric_description=f"Displays {wd.widget_type.value} visualization",
                        calculation_explanation="Based on the configured fields and aggregations",
                        business_insight=f"Provides insights through {wd.widget_type.value} visualization",
                    ))
        
        return MetricsDiscoveryResult(
            dashboard_id=dashboard_id,
            widget_definitions=widget_definitions,
            insights=insights,
            total_widgets=total_widgets,
            analysis_text=analysis_text,
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to analyze metrics: {str(e)}")


# =============================================================================
# Preferences and States Routes
# =============================================================================


@api.get("/preferences", response_model=UserPreference, operation_id="getPreferences")
def get_preferences(obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)]):
    """Get user preferences"""
    user = obo_ws.current_user.me()
    user_id = user.user_name
    
    if user_id in _user_preferences:
        return _user_preferences[user_id]
    
    # Return default preferences
    return UserPreference(user_id=user_id)


@api.put("/preferences", response_model=UserPreference, operation_id="updatePreferences")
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


@api.get("/states", response_model=list[DashboardState], operation_id="getSavedStates")
def get_saved_states(obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)]):
    """Get saved dashboard states for user"""
    user = obo_ws.current_user.me()
    user_id = user.user_name
    
    return _dashboard_states.get(user_id, [])


# =============================================================================
# Generate Flow Routes (AI Dashboard Generation with Confirm/Refine)
# =============================================================================


@api.post("/generate", response_model=AgentResponse, operation_id="generateDashboard")
def generate_dashboard(
    request: Annotated[GenerateDashboardRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Generate dashboard config with AI reasoning (no creation yet)"""
    session_id = str(uuid.uuid4())
    
    # Get table metadata for context
    parts = request.table_name.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=400, detail="table_name must be in format catalog.schema.table")
    
    catalog, schema, table = parts
    
    try:
        table_info = obo_ws.tables.get(full_name=request.table_name)
        columns = [col.name for col in table_info.columns] if table_info.columns else []
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Table not found: {str(e)}")
    
    # Create session
    session = ConversationSession(
        session_id=session_id,
        user_id=obo_ws.current_user.me().user_name,
        context_type=ContextType.GENERATION,
        status=SessionStatus.IN_PROGRESS,
    )
    
    # Add user message
    user_msg = ConversationMessage(
        id=str(uuid.uuid4()),
        role=ConversationRole.USER,
        content=request.prompt,
        context_type=ContextType.GENERATION,
        metadata={"table_name": request.table_name, "columns": columns},
    )
    session.messages.append(user_msg)
    
    # Generate AI response (placeholder - full implementation needs LLM)
    reasoning = f"""Based on your request "{request.prompt}" for table {request.table_name}, I suggest the following dashboard:

**Widget Selection:**
1. Counter widgets for key metrics
2. Filter widget for interactive data exploration
3. Bar chart for categorical comparisons
4. Line chart for temporal trends (if date columns available)
5. Table for detailed data view

**Layout Strategy:**
- Top row: KPIs (counters) and filter
- Middle: Charts showing trends and comparisons
- Bottom: Detailed data table

**Reasoning:**
- Counters provide at-a-glance KPIs
- Charts help visualize patterns
- Table allows detailed exploration

Available columns: {', '.join(columns[:10])}{'...' if len(columns) > 10 else ''}
"""
    
    # Create widget suggestions
    widgets = [
        WidgetSuggestion(widget_type=WidgetType.COUNTER, title="Total Count", reason="Key metric for overview"),
        WidgetSuggestion(widget_type=WidgetType.FILTER, title="Filter", reason="Enable interactive filtering"),
        WidgetSuggestion(widget_type=WidgetType.BAR_CHART, title="Category Breakdown", reason="Compare across categories"),
        WidgetSuggestion(widget_type=WidgetType.TABLE, title="Data Details", reason="View raw data"),
    ]
    
    # Proposed config (placeholder)
    proposed_config = {
        "dashboard_name": f"Dashboard for {table}",
        "table_name": request.table_name,
        "columns": columns,
        "widgets_created": [w.title for w in widgets],
    }
    
    # Add agent message
    agent_msg = ConversationMessage(
        id=str(uuid.uuid4()),
        role=ConversationRole.AGENT,
        content="I've analyzed your request and prepared a dashboard design.",
        reasoning=reasoning,
        context_type=ContextType.GENERATION,
    )
    session.messages.append(agent_msg)
    session.proposed_config = proposed_config
    
    # Store session
    _sessions[session_id] = session
    
    return AgentResponse(
        reasoning=reasoning,
        proposed_result=proposed_config,
        requires_confirmation=True,
        widgets=widgets,
        summary=f"Dashboard with {len(widgets)} widgets for {table}",
        session_id=session_id,
    )


@api.post("/generate/{session_id}/refine", response_model=AgentResponse, operation_id="refineGeneration")
def refine_generation(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[RefineRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Refine dashboard generation with user feedback"""
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session = _sessions[session_id]
    if session.status == SessionStatus.CONFIRMED:
        raise HTTPException(status_code=400, detail="Session already confirmed")
    
    # Add user feedback message
    user_msg = ConversationMessage(
        id=str(uuid.uuid4()),
        role=ConversationRole.USER,
        content=request.feedback,
        context_type=ContextType.GENERATION,
    )
    session.messages.append(user_msg)
    
    # Generate refined response (placeholder - needs LLM)
    reasoning = f"""Based on your feedback: "{request.feedback}"

I've updated the dashboard design to address your concerns.

**Changes Made:**
- Incorporated your suggestions into the widget selection
- Adjusted the layout for better visibility
- Updated the aggregations as requested

The refined design is ready for your review.
"""
    
    # Add agent message
    agent_msg = ConversationMessage(
        id=str(uuid.uuid4()),
        role=ConversationRole.AGENT,
        content="I've refined the design based on your feedback.",
        reasoning=reasoning,
        context_type=ContextType.GENERATION,
    )
    session.messages.append(agent_msg)
    session.updated_at = datetime.utcnow()
    
    return AgentResponse(
        reasoning=reasoning,
        proposed_result=session.proposed_config,
        requires_confirmation=True,
        summary="Refined dashboard design ready for confirmation",
        session_id=session_id,
    )


@api.post("/generate/{session_id}/confirm", response_model=DashboardCreateResponse, operation_id="confirmGeneration")
def confirm_generation(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[ConfirmRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Confirm and create the dashboard"""
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session = _sessions[session_id]
    
    if not request.apply:
        session.status = SessionStatus.CANCELLED
        session.updated_at = datetime.utcnow()
        raise HTTPException(status_code=200, detail="Generation cancelled")
    
    session.status = SessionStatus.CONFIRMED
    session.updated_at = datetime.utcnow()
    
    # Now create the dashboard (placeholder - needs full implementation)
    config = session.proposed_config or {}
    dashboard_name = config.get("dashboard_name", "AI Generated Dashboard")
    
    try:
        # Create a minimal dashboard config
        dashboard_config = {
            "datasets": [],
            "pages": [
                {
                    "name": "main",
                    "displayName": "Overview",
                    "layout": [],
                    "pageType": "PAGE_TYPE_CANVAS",
                }
            ],
        }
        
        dashboard = obo_ws.lakeview.create(
            display_name=dashboard_name,
            serialized_dashboard=json.dumps(dashboard_config),
            parent_path="/Shared",
        )
        
        obo_ws.lakeview.publish(dashboard.dashboard_id)
        
        workspace_url = obo_ws.config.host
        embed_url = f"{workspace_url}/embed/dashboardsv3/{dashboard.dashboard_id}"
        dashboard_url = f"{workspace_url}/dashboardsv3/{dashboard.dashboard_id}"
        
        session.dashboard_id = dashboard.dashboard_id
        
        return DashboardCreateResponse(
            dashboard_id=dashboard.dashboard_id,
            name=dashboard_name,
            embed_url=embed_url,
            dashboard_url=dashboard_url,
            widgets_created=config.get("widgets_created", []),
            reasoning=session.messages[-1].reasoning if session.messages else None,
        )
    
    except Exception as e:
        session.status = SessionStatus.PENDING
        raise HTTPException(status_code=500, detail=f"Failed to create dashboard: {str(e)}")


# =============================================================================
# Infusion Flow Routes (Design Infusion with Confirm/Refine)
# =============================================================================


@api.post("/infusion/preview", response_model=InfusionResponse, operation_id="previewInfusion")
def preview_infusion(
    request: Annotated[InfusionRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
):
    """Generate infusion design with AI reasoning (no apply yet)"""
    session_id = str(uuid.uuid4())
    
    # Create session
    session = ConversationSession(
        session_id=session_id,
        user_id=obo_ws.current_user.me().user_name,
        dashboard_id=request.dashboard_id,
        context_type=ContextType.INFUSION,
        status=SessionStatus.IN_PROGRESS,
    )
    
    # Add user message
    user_msg = ConversationMessage(
        id=str(uuid.uuid4()),
        role=ConversationRole.USER,
        content=f"Apply {request.mode.value} infusion: {request.content[:100]}..." if len(request.content) > 100 else request.content,
        context_type=ContextType.INFUSION,
        metadata={"mode": request.mode.value, "dashboard_id": request.dashboard_id},
    )
    session.messages.append(user_msg)
    
    # Get dashboard config for context-aware design generation
    dashboard_config = None
    if request.dashboard_id:
        try:
            dashboard = obo_ws.lakeview.get(request.dashboard_id)
            if dashboard.serialized_dashboard:
                dashboard_config = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
        except Exception:
            pass  # Continue without dashboard context
    
    # Generate design using LLM based on mode
    if request.mode.value == "image":
        # Use vision LLM to extract design from image
        result, ui_settings_data = extract_design_from_image(
            contents=request.content,
            filename="uploaded_image.jpg",
            llm_client=llm_client,
        )
    else:
        # Use LLM to generate design from text prompt
        if dashboard_config:
            # Use analysis-aware generation for better context
            analysis, reasoning_data, ui_settings_data, analysis_text, reasoning_text = generate_design_with_analysis(
                prompt_text=request.content,
                dashboard_config=dashboard_config,
                llm_client=llm_client,
            )
            result = reasoning_data if reasoning_data else {"error": "Failed to generate design"}
        else:
            result, ui_settings_data = generate_design_from_prompt(
                prompt_text=request.content,
                llm_client=llm_client,
            )
    
    # Handle errors from LLM
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    
    # Extract design data from result
    extracted_data = result.get("extracted_data") or result.get("design", {})
    
    design = DesignExtraction(
        canvas_background_color=extracted_data.get("canvasBackgroundColor", "#FAFAFB"),
        widget_background_color=extracted_data.get("widgetBackgroundColor", "#FFFFFF"),
        widget_border_color=extracted_data.get("widgetBorderColor", "#E0E0E0"),
        font_color=extracted_data.get("fontColor", "#11171C"),
        visualization_colors=extracted_data.get("visualizationColors", ["#077A9D", "#FFAB00", "#00A972", "#FF3621", "#8BCAE7"]),
        font_family=extracted_data.get("fontFamily", "Arial"),
    )
    
    # Build reasoning text
    if "reasoning" in result:
        reasoning = result["reasoning"]
    elif "summary" in result:
        reasoning = f"""**Summary:** {result.get('summary', '')}

**Current Style Feedback:** {result.get('current_style_feedback', '')}

**Design Reasoning:** {result.get('reasoning', '')}"""
    else:
        reasoning = f"""Based on your {request.mode.value} input, I've analyzed the design and generated the following theme:

**Color Analysis:**
- Canvas Background: {design.canvas_background_color}
- Widget Background: {design.widget_background_color}
- Font Color: {design.font_color}

**Font Selection:**
- {design.font_family}

**Visualization Palette:**
- {len(design.visualization_colors)} distinct colors for chart differentiation
"""
    
    # Build ui_settings from the LLM response or construct from design
    if ui_settings_data and "uiSettings" in ui_settings_data:
        ui_settings = ui_settings_data["uiSettings"]
    elif ui_settings_data:
        ui_settings = ui_settings_data
    else:
        ui_settings = {
            "theme": {
                "canvasBackgroundColor": {"light": design.canvas_background_color, "dark": "#1F272D"},
                "widgetBackgroundColor": {"light": design.widget_background_color, "dark": "#11171C"},
                "widgetBorderColor": {"light": design.widget_border_color},
                "fontColor": {"light": design.font_color, "dark": "#E8ECF0"},
                "selectionColor": {"light": "#2272B4", "dark": "#8ACAFF"},
                "visualizationColors": design.visualization_colors,
                "widgetHeaderAlignment": "LEFT",
                "fontFamily": design.font_family,
            },
            "genieSpace": {"isEnabled": False, "enablementMode": "DISABLED"},
            "applyModeEnabled": False,
        }
    
    # Add agent message
    agent_msg = ConversationMessage(
        id=str(uuid.uuid4()),
        role=ConversationRole.AGENT,
        content="I've analyzed your design input and prepared a theme.",
        reasoning=reasoning,
        context_type=ContextType.INFUSION,
    )
    session.messages.append(agent_msg)
    session.proposed_config = {
        "design": design.model_dump(),
        "ui_settings": ui_settings,
        "original_prompt": request.content,
        "previous_reasoning": reasoning,
    }
    
    # Store session
    _sessions[session_id] = session
    
    return InfusionResponse(
        session_id=session_id,
        design=design,
        reasoning=reasoning,
        ui_settings=ui_settings,
        requires_confirmation=True,
    )


@api.post("/infusion/{session_id}/refine", response_model=InfusionResponse, operation_id="refineInfusion")
def refine_infusion(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[RefineRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
):
    """Refine infusion with user feedback"""
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session = _sessions[session_id]
    if session.status == SessionStatus.CONFIRMED:
        raise HTTPException(status_code=400, detail="Session already confirmed")
    
    # Add user feedback
    user_msg = ConversationMessage(
        id=str(uuid.uuid4()),
        role=ConversationRole.USER,
        content=request.feedback,
        context_type=ContextType.INFUSION,
    )
    session.messages.append(user_msg)
    
    # Get previous config from session
    prev_config = session.proposed_config or {}
    prev_design = prev_config.get("design", {})
    original_prompt = prev_config.get("original_prompt", "")
    previous_reasoning = prev_config.get("previous_reasoning", "")
    
    # Get dashboard config for context
    dashboard_config = None
    if session.dashboard_id:
        try:
            dashboard = obo_ws.lakeview.get(session.dashboard_id)
            if dashboard.serialized_dashboard:
                dashboard_config = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
        except Exception:
            pass
    
    # Use LLM to refine the design based on feedback
    reasoning_data, ui_settings_data, reasoning_text = refine_design_from_feedback(
        original_prompt=original_prompt,
        feedback_prompt=request.feedback,
        previous_reasoning=previous_reasoning,
        previous_design=prev_design,
        dashboard_config=dashboard_config or {},
        llm_client=llm_client,
    )
    
    # Handle errors from LLM
    if "error" in reasoning_data:
        raise HTTPException(status_code=500, detail=reasoning_data["error"])
    
    # Extract design data from result
    extracted_data = reasoning_data.get("design", prev_design)
    
    design = DesignExtraction(
        canvas_background_color=extracted_data.get("canvasBackgroundColor") or extracted_data.get("canvas_background_color", "#FAFAFB"),
        widget_background_color=extracted_data.get("widgetBackgroundColor") or extracted_data.get("widget_background_color", "#FFFFFF"),
        widget_border_color=extracted_data.get("widgetBorderColor") or extracted_data.get("widget_border_color", "#E0E0E0"),
        font_color=extracted_data.get("fontColor") or extracted_data.get("font_color", "#11171C"),
        visualization_colors=extracted_data.get("visualizationColors") or extracted_data.get("visualization_colors", ["#077A9D", "#FFAB00", "#00A972", "#FF3621", "#8BCAE7"]),
        font_family=extracted_data.get("fontFamily") or extracted_data.get("font_family", "Arial"),
    )
    
    # Build reasoning text
    reasoning = f"""**Summary:** {reasoning_data.get('summary', '')}

**Previous Style Feedback:** {reasoning_data.get('current_style_feedback', '')}

**Refinement Reasoning:** {reasoning_data.get('reasoning', reasoning_text or '')}
"""
    
    # Build ui_settings from the LLM response
    if ui_settings_data and "uiSettings" in ui_settings_data:
        ui_settings = ui_settings_data["uiSettings"]
    elif ui_settings_data:
        ui_settings = ui_settings_data
    else:
        ui_settings = {
            "theme": {
                "canvasBackgroundColor": {"light": design.canvas_background_color, "dark": "#1F272D"},
                "widgetBackgroundColor": {"light": design.widget_background_color, "dark": "#11171C"},
                "widgetBorderColor": {"light": design.widget_border_color},
                "fontColor": {"light": design.font_color, "dark": "#E8ECF0"},
                "selectionColor": {"light": "#2272B4", "dark": "#8ACAFF"},
                "visualizationColors": design.visualization_colors,
                "widgetHeaderAlignment": "LEFT",
                "fontFamily": design.font_family,
            },
            "genieSpace": {"isEnabled": False, "enablementMode": "DISABLED"},
            "applyModeEnabled": False,
        }
    
    # Add agent message
    agent_msg = ConversationMessage(
        id=str(uuid.uuid4()),
        role=ConversationRole.AGENT,
        content="Design refined based on your feedback.",
        reasoning=reasoning,
        context_type=ContextType.INFUSION,
    )
    session.messages.append(agent_msg)
    session.updated_at = datetime.utcnow()
    
    # Update session with new design
    session.proposed_config = {
        "design": design.model_dump(),
        "ui_settings": ui_settings,
        "original_prompt": original_prompt,
        "previous_reasoning": reasoning,
    }
    
    return InfusionResponse(
        session_id=session_id,
        design=design,
        reasoning=reasoning,
        ui_settings=ui_settings,
        requires_confirmation=True,
    )


@api.post("/infusion/{session_id}/confirm", operation_id="confirmInfusion")
def confirm_infusion(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[ConfirmRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Confirm and apply design to dashboard"""
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session = _sessions[session_id]
    
    if not request.apply:
        session.status = SessionStatus.CANCELLED
        session.updated_at = datetime.utcnow()
        return {"success": False, "message": "Infusion cancelled"}
    
    if not session.dashboard_id:
        raise HTTPException(status_code=400, detail="No dashboard associated with this session")
    
    try:
        # Get current dashboard (includes etag for optimistic concurrency)
        dashboard = obo_ws.lakeview.get(session.dashboard_id)
        serialized = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
        
        # Apply ui_settings from session
        ui_settings = session.proposed_config.get("ui_settings", {}) if session.proposed_config else {}
        serialized["uiSettings"] = ui_settings
        
        # Update dashboard - modify the dashboard object and pass it to update
        # SDK >=0.74 expects a dashboard object, not serialized_dashboard string
        dashboard.serialized_dashboard = json.dumps(serialized)
        obo_ws.lakeview.update(
            dashboard_id=session.dashboard_id,
            dashboard=dashboard,
        )
        
        obo_ws.lakeview.publish(session.dashboard_id)
        
        session.status = SessionStatus.CONFIRMED
        session.updated_at = datetime.utcnow()
        
        return {"success": True, "dashboard_id": session.dashboard_id, "message": "Design applied successfully"}
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to apply design: {str(e)}")


# =============================================================================
# Modify Flow Routes (Dashboard Modification with Confirm/Refine)
# =============================================================================


def _extract_table_name_from_sql(query: str) -> str | None:
    """
    Extract table name from SQL query using multiple patterns.
    Handles various SQL formatting styles.
    """
    import re
    
    # Normalize whitespace (replace newlines and multiple spaces with single space)
    normalized_query = " ".join(query.split())
    
    # Pattern 1: Standard format with backticks: FROM `catalog`.`schema`.`table`
    pattern1 = r'FROM\s+`([^`]+)`\s*\.\s*`([^`]+)`\s*\.\s*`([^`]+)`'
    match = re.search(pattern1, normalized_query, re.IGNORECASE)
    if match:
        return f"{match.group(1)}.{match.group(2)}.{match.group(3)}"
    
    # Pattern 2: Mixed format: FROM `catalog`.`schema`.table or catalog.schema.`table`
    pattern2 = r'FROM\s+`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?'
    match = re.search(pattern2, normalized_query, re.IGNORECASE)
    if match:
        return f"{match.group(1)}.{match.group(2)}.{match.group(3)}"
    
    # Pattern 3: Two-part name (schema.table) - less common but possible
    pattern3 = r'FROM\s+`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?(?:\s|$|WHERE|ORDER|GROUP|LIMIT)'
    match = re.search(pattern3, normalized_query, re.IGNORECASE)
    if match:
        # Can't determine full path, return None
        return None
    
    return None


def _get_columns_from_query_execution(
    obo_ws: WorkspaceClient,
    sql_query: str,
    warehouse_id: str
) -> list:
    """
    Execute a query with LIMIT 0 to get the actual result schema.
    This captures all columns including JOINed tables, aliases, and calculated fields.
    
    Args:
        obo_ws: Databricks workspace client
        sql_query: The SQL query to analyze
        warehouse_id: SQL warehouse ID for execution
        
    Returns:
        List of column dicts with 'name' and 'type' (no comments/is_measure yet)
    """
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        # Clean the query: strip trailing semicolons and whitespace
        clean_query = sql_query.strip().rstrip(';').strip()
        
        # Wrap query to get schema without fetching data
        schema_query = f"SELECT * FROM ({clean_query}) AS _schema_query LIMIT 0"
        
        response = obo_ws.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=schema_query,
            wait_timeout='30s'
        )
        
        if response.status and response.status.state == StatementState.FAILED:
            error_msg = str(response.status.error) if response.status.error else "Unknown error"
            logger.warning(f"Query execution failed for schema extraction: {error_msg}")
            return []
        
        columns = []
        if response.manifest and response.manifest.schema and response.manifest.schema.columns:
            for col in response.manifest.schema.columns:
                columns.append({
                    'name': col.name,
                    'type': str(col.type_name) if col.type_name else 'STRING',
                    'comment': '',
                    'is_measure': False
                })
            logger.debug(f"Extracted {len(columns)} columns from query execution")
        
        return columns
        
    except Exception as e:
        logger.warning(f"Failed to get columns from query execution: {str(e)}")
        return []


def _extract_all_table_names_from_sql(sql_query: str) -> list:
    """
    Extract ALL table names from a SQL query (including JOINs).
    Returns fully qualified table names (catalog.schema.table).
    
    Args:
        sql_query: SQL query string
        
    Returns:
        List of fully qualified table names
    """
    import re
    
    # Remove comments
    sql_query = re.sub(r'--.*$', '', sql_query, flags=re.MULTILINE)
    sql_query = re.sub(r'/\*.*?\*/', '', sql_query, flags=re.DOTALL)
    
    # Normalize whitespace
    normalized_query = ' '.join(sql_query.split())
    
    tables = []
    
    # Pattern to match fully qualified table names after FROM or JOIN
    # Matches: catalog.schema.table or `catalog`.`schema`.`table` (with backticks)
    pattern = r'(?:FROM|JOIN)\s+`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?'
    
    for match in re.finditer(pattern, normalized_query, re.IGNORECASE):
        table_name = f"{match.group(1)}.{match.group(2)}.{match.group(3)}"
        if table_name not in tables:
            tables.append(table_name)
    
    return tables


def _extract_columns_metadata(obo_ws: WorkspaceClient, serialized: dict, warehouse_id: str = None) -> list:
    """
    Extract column metadata from dashboard datasets.
    
    Uses a hybrid approach:
    1. Execute dataset query with LIMIT 0 to get actual result columns
       (captures JOINs, aliases, calculated fields)
    2. Enrich with Unity Catalog metadata (comments, is_measure) where available
    
    Args:
        obo_ws: Databricks workspace client
        serialized: Dashboard serialized config
        warehouse_id: SQL warehouse ID (falls back to config if not provided)
        
    Returns:
        List of column metadata dicts
    """
    import logging
    logger = logging.getLogger(__name__)
    
    # Use provided warehouse_id or fall back to config
    wh_id = warehouse_id or conf.databricks.warehouse_id
    if not wh_id:
        logger.warning("No warehouse_id available - falling back to UC-only column extraction")
        return _extract_columns_metadata_legacy(obo_ws, serialized)
    
    columns_metadata = []
    datasets = serialized.get("datasets", [])
    
    logger.info(f"Extracting columns from {len(datasets)} dataset(s) using query execution")
    
    for dataset in datasets:
        dataset_name = dataset.get("displayName", dataset.get("name", "unknown"))
        sql_query = None
        
        # Get the SQL query from the dataset
        if "asset_name" in dataset:
            # For metric views, construct a simple SELECT query
            asset_name = dataset["asset_name"]
            sql_query = f"SELECT * FROM {asset_name}"
            logger.debug(f"Dataset '{dataset_name}': Using asset_name = {asset_name}")
        elif "queryLines" in dataset:
            sql_query = "".join(dataset.get("queryLines", []))
            logger.debug(f"Dataset '{dataset_name}': Using queryLines")
        elif "query" in dataset:
            sql_query = dataset.get("query", "")
            logger.debug(f"Dataset '{dataset_name}': Using query field")
        else:
            logger.warning(f"Dataset '{dataset_name}': No asset_name, queryLines, or query field found")
            continue
        
        if not sql_query or not sql_query.strip():
            logger.warning(f"Dataset '{dataset_name}': Empty SQL query")
            continue
        
        # Step 1: Get columns from query execution (captures all columns including JOINs)
        query_columns = _get_columns_from_query_execution(obo_ws, sql_query, wh_id)
        
        if not query_columns:
            # Fallback to UC-only approach if query execution fails
            logger.warning(f"Dataset '{dataset_name}': Query execution failed, falling back to UC extraction")
            table_name = _extract_table_name_from_sql(sql_query) if "asset_name" not in dataset else dataset.get("asset_name")
            if table_name:
                try:
                    cols, _, _, _ = get_table_columns(obo_ws, table_name)
                    query_columns = cols
                except Exception as e:
                    logger.error(f"Dataset '{dataset_name}': UC fallback also failed: {str(e)}")
                    continue
        
        # Step 2: Build UC metadata lookup from all tables in the query
        uc_columns = {}
        table_names = _extract_all_table_names_from_sql(sql_query)
        if "asset_name" in dataset:
            table_names.append(dataset["asset_name"])
        
        for table_name in table_names:
            try:
                cols, _, _, _ = get_table_columns(obo_ws, table_name)
                for col in cols:
                    # Store by column name for lookup
                    uc_columns[col['name']] = col
            except Exception as e:
                logger.debug(f"Could not get UC metadata for {table_name}: {str(e)}")
        
        # Step 3: Enrich query columns with UC metadata
        existing_names = {c['name'] for c in columns_metadata}
        added_count = 0
        
        for col in query_columns:
            if col['name'] in existing_names:
                continue
            
            # Enrich with UC metadata if available
            if col['name'] in uc_columns:
                uc_col = uc_columns[col['name']]
                col['comment'] = uc_col.get('comment', '')
                col['is_measure'] = uc_col.get('is_measure', False)
            
            columns_metadata.append(col)
            existing_names.add(col['name'])
            added_count += 1
        
        logger.info(f"Dataset '{dataset_name}': Added {added_count} columns (query execution + UC enrichment)")
    
    logger.info(f"Total columns extracted: {len(columns_metadata)}")
    if columns_metadata:
        logger.debug(f"Column names: {[c['name'] for c in columns_metadata]}")
    
    return columns_metadata


def _extract_columns_metadata_legacy(obo_ws: WorkspaceClient, serialized: dict) -> list:
    """
    Legacy column extraction using only Unity Catalog metadata.
    Used as fallback when warehouse_id is not available.
    """
    import logging
    logger = logging.getLogger(__name__)
    
    columns_metadata = []
    datasets = serialized.get("datasets", [])
    
    logger.info(f"[Legacy] Extracting columns from {len(datasets)} dataset(s)")
    
    for dataset in datasets:
        dataset_name = dataset.get("displayName", dataset.get("name", "unknown"))
        table_name = None
        
        if "asset_name" in dataset:
            table_name = dataset["asset_name"]
        elif "queryLines" in dataset:
            query = "".join(dataset.get("queryLines", []))
            table_name = _extract_table_name_from_sql(query)
        elif "query" in dataset:
            query = dataset.get("query", "")
            table_name = _extract_table_name_from_sql(query)
        
        if table_name:
            try:
                cols, _, _, _ = get_table_columns(obo_ws, table_name)
                if cols:
                    existing_names = {c['name'] for c in columns_metadata}
                    for col in cols:
                        if col['name'] not in existing_names:
                            columns_metadata.append(col)
                            existing_names.add(col['name'])
            except Exception as e:
                logger.error(f"Dataset '{dataset_name}': Failed to get columns: {str(e)}")
    
    return columns_metadata


@api.post("/modify", response_model=AgentResponse, operation_id="modifyDashboard")
def modify_dashboard(
    dashboard_id: Annotated[str, Query(description="Dashboard ID to modify")],
    prompt: Annotated[str, Body(embed=True, description="Modification request")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Generate modification plan with AI reasoning (no apply yet)"""
    
    try:
        # Get current dashboard
        dashboard = obo_ws.lakeview.get(dashboard_id)
        serialized = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Dashboard not found: {str(e)}")
    
    # Extract column metadata from datasets for LLM context
    columns_metadata = _extract_columns_metadata(obo_ws, serialized)
    
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"Modification request: '{prompt[:100]}...' with {len(columns_metadata)} columns available")
    if columns_metadata:
        logger.info(f"Available columns for LLM: {[c['name'] for c in columns_metadata[:20]]}{'...' if len(columns_metadata) > 20 else ''}")
    else:
        logger.warning("No columns extracted - LLM will have limited context")
    
    if USE_LANGGRAPH_MODIFICATION:
        # LangGraph-based modification
        result = analyze_modification_request(
            prompt=prompt,
            dashboard_config=serialized,
            llm_client=llm_client,
            columns_metadata=columns_metadata,  # Always pass the list, even if empty
        )
        
        # Store session info in database
        proposed_config = {
            "langgraph_session_id": result.get("session_id"),
            "current_config": serialized,
            "original_prompt": prompt,
            "columns_metadata": columns_metadata,
        }
        
        conv_session = db_service.create_conversation_session(
            session=db_session,
            user_id=obo_ws.current_user.me().user_name,
            dashboard_id=dashboard_id,
            context_type="modification",
            status="in_progress",
            proposed_config=proposed_config,
        )
        
        # Convert context trace to ContextTraceEntry models
        context_trace = [
            ContextTraceEntry(
                step=entry.get("step", ""),
                source=entry.get("source", "system"),
                content=entry.get("content", ""),
                timestamp=entry.get("timestamp", ""),
            )
            for entry in result.get("context_trace", [])
        ]
        
        return AgentResponse(
            reasoning=result.get("reasoning", ""),
            proposed_result={
                "dashboard_id": dashboard_id,
                "modifications": {"add": [], "remove": [], "modify": []},  # Will be populated from proposed_changes
                "summary": result.get("reasoning", ""),
            },
            requires_confirmation=True,
            summary=result.get("reasoning", "Modification plan ready for review"),
            session_id=conv_session.session_id,
            intent=result.get("intent"),
            audience=result.get("audience"),
            context_trace=context_trace,
            proposed_changes=result.get("proposed_changes", []),
        )
    
    else:
        # Legacy modification
        modification_plan, reasoning = analyze_modification_request(
            prompt=prompt,
            dashboard_config=serialized,
            llm_client=llm_client,
            columns_metadata=columns_metadata if columns_metadata else None,
        )
        
        # Check for errors
        if "error" in modification_plan:
            raise HTTPException(status_code=500, detail=modification_plan["error"])
        
        # Create session in database with proposed config
        proposed_config = {
            "modification_plan": modification_plan,
            "current_config": serialized,
            "original_prompt": prompt,
            "columns_metadata": columns_metadata,
        }
        
        conv_session = db_service.create_conversation_session(
            session=db_session,
            user_id=obo_ws.current_user.me().user_name,
            dashboard_id=dashboard_id,
            context_type="modification",
            status="in_progress",
            proposed_config=proposed_config,
        )
        
        # Add messages to database
        db_service.add_user_message(
            session=db_session,
            session_id=conv_session.session_id,
            content=prompt,
            context_type="modification",
            message_metadata={"dashboard_id": dashboard_id},
        )
        
        db_service.add_agent_message(
            session=db_session,
            session_id=conv_session.session_id,
            content="I've analyzed the dashboard and prepared a modification plan.",
            reasoning=reasoning,
            context_type="modification",
        )
        
        return AgentResponse(
            reasoning=reasoning,
            proposed_result={
                "dashboard_id": dashboard_id,
                "modifications": modification_plan.get("modifications", {}),
                "summary": modification_plan.get("summary", ""),
            },
            requires_confirmation=True,
            summary=modification_plan.get("summary", "Modification plan ready for review"),
            session_id=conv_session.session_id,
        )


@api.post("/modify/{session_id}/refine", response_model=AgentResponse, operation_id="refineModification")
def refine_modification_endpoint(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[RefineRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Refine modification with user feedback"""
    # Get session from database
    conv_session = db_service.get_conversation_session(db_session, session_id)
    if not conv_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if conv_session.status == "confirmed":
        raise HTTPException(status_code=400, detail="Session already confirmed")
    
    prev_config = conv_session.proposed_config or {}
    
    if USE_LANGGRAPH_MODIFICATION:
        # LangGraph-based refinement
        langgraph_session_id = prev_config.get("langgraph_session_id")
        if not langgraph_session_id:
            raise HTTPException(status_code=400, detail="LangGraph session not found")
        
        result = refine_modification_request(
            feedback=request.feedback,
            thread_id=langgraph_session_id,
            llm_client=llm_client,
        )
        
        # Update session
        prev_config["langgraph_session_id"] = result.get("session_id", langgraph_session_id)
        db_service.update_conversation_session(
            session=db_session,
            session_id=session_id,
            proposed_config=prev_config,
        )
        
        # Convert context trace
        context_trace = [
            ContextTraceEntry(
                step=entry.get("step", ""),
                source=entry.get("source", "system"),
                content=entry.get("content", ""),
                timestamp=entry.get("timestamp", ""),
            )
            for entry in result.get("context_trace", [])
        ]
        
        return AgentResponse(
            reasoning=result.get("reasoning", ""),
            proposed_result={
                "dashboard_id": conv_session.dashboard_id,
                "modifications": {"add": [], "remove": [], "modify": []},
                "summary": result.get("reasoning", ""),
            },
            requires_confirmation=True,
            summary=result.get("reasoning", "Refined modification plan ready"),
            session_id=session_id,
            intent=result.get("intent"),
            audience=result.get("audience"),
            context_trace=context_trace,
            proposed_changes=result.get("proposed_changes", []),
        )
    
    else:
        # Legacy refinement
        previous_plan = prev_config.get("modification_plan", {})
        current_config = prev_config.get("current_config", {})
        original_prompt = prev_config.get("original_prompt", "")
        columns_metadata = prev_config.get("columns_metadata", [])
        
        db_service.add_user_message(
            session=db_session,
            session_id=session_id,
            content=request.feedback,
            context_type="modification",
        )
        
        refined_plan, reasoning = refine_modification_request(
            original_prompt=original_prompt,
            feedback=request.feedback,
            previous_plan=previous_plan,
            dashboard_config=current_config,
            llm_client=llm_client,
            columns_metadata=columns_metadata if columns_metadata else None,
        )
        
        if "error" in refined_plan:
            raise HTTPException(status_code=500, detail=refined_plan["error"])
        
        db_service.add_agent_message(
            session=db_session,
            session_id=session_id,
            content="Modification plan updated based on your feedback.",
            reasoning=reasoning,
            context_type="modification",
        )
        
        new_proposed_config = {
            "modification_plan": refined_plan,
            "current_config": current_config,
            "original_prompt": original_prompt,
            "columns_metadata": columns_metadata,
        }
        
        db_service.update_conversation_session(
            session=db_session,
            session_id=session_id,
            proposed_config=new_proposed_config,
        )
        
        return AgentResponse(
            reasoning=reasoning,
            proposed_result={
                "dashboard_id": conv_session.dashboard_id,
                "modifications": refined_plan.get("modifications", {}),
                "summary": refined_plan.get("summary", ""),
            },
            requires_confirmation=True,
            summary=refined_plan.get("summary", "Refined modification plan ready"),
            session_id=session_id,
        )


@api.post("/modify/{session_id}/confirm", operation_id="confirmModification")
def confirm_modification_endpoint(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[ConfirmRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Confirm and apply modifications to dashboard"""
    # Get session from database
    conv_session = db_service.get_conversation_session(db_session, session_id)
    if not conv_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if not request.apply:
        db_service.cancel_session(db_session, session_id)
        return {"success": False, "message": "Modification cancelled"}
    
    if not conv_session.dashboard_id:
        raise HTTPException(status_code=400, detail="No dashboard associated with this session")
    
    try:
        proposed_config = conv_session.proposed_config or {}
        
        if USE_LANGGRAPH_MODIFICATION:
            # LangGraph-based confirmation
            langgraph_session_id = proposed_config.get("langgraph_session_id")
            if not langgraph_session_id:
                raise HTTPException(status_code=400, detail="LangGraph session not found")
            
            result = langgraph_confirm_modification(
                thread_id=langgraph_session_id,
                llm_client=llm_client,
            )
            
            if not result.get("success"):
                raise HTTPException(status_code=500, detail=result.get("error", "Failed to apply modifications"))
            
            updated_config = result.get("dashboard_config")
            if not updated_config:
                raise HTTPException(status_code=500, detail="No updated configuration returned")
            
        else:
            # Legacy confirmation
            modification_plan = proposed_config.get("modification_plan", {})
            current_config = proposed_config.get("current_config", {})
            
            if not current_config:
                raise HTTPException(status_code=400, detail="No dashboard configuration in session")
            
            updated_config = apply_modifications(
                dashboard_config=current_config,
                modification_plan=modification_plan,
            )
        
        # Get the dashboard object and update
        dashboard = obo_ws.lakeview.get(conv_session.dashboard_id)
        dashboard.serialized_dashboard = json.dumps(updated_config)
        obo_ws.lakeview.update(
            dashboard_id=conv_session.dashboard_id,
            dashboard=dashboard,
        )
        
        # Publish the updated dashboard
        obo_ws.lakeview.publish(conv_session.dashboard_id)
        
        # Mark session as confirmed in database
        db_service.confirm_session(db_session, session_id)
        
        return {
            "success": True,
            "dashboard_id": conv_session.dashboard_id,
            "message": "Modifications applied successfully",
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to apply modifications: {str(e)}")


# =============================================================================
# Conversations Route
# =============================================================================


@api.get("/conversations/{session_id}", response_model=ConversationSession, operation_id="getConversation")
def get_conversation(
    session_id: Annotated[str, Path(description="Session ID")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Get conversation history for a session"""
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session = _sessions[session_id]
    
    # Verify user owns this session
    current_user = obo_ws.current_user.me().user_name
    if session.user_id and session.user_id != current_user:
        raise HTTPException(status_code=403, detail="Access denied")
    
    return session
