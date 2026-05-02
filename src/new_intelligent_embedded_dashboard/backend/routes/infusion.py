import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Path, Body
from typing import Annotated

from databricks.sdk import WorkspaceClient
from sqlmodel import Session as DBSession

from ..models import (
    InfusionRequest,
    InfusionResponse,
    DesignExtraction,
    RefineRequest,
    ConfirmRequest,
)
from ..dependencies import get_obo_ws, get_llm_client, get_session
from ..services import db_service
from ..services.design_infusion import (
    extract_design_from_image,
    generate_design_from_prompt,
    generate_design_with_analysis,
    refine_design_from_feedback,
)

router = APIRouter()


@router.post("/dashboards/{dashboard_id}/infusion", response_model=InfusionResponse, operation_id="applyInfusion")
def apply_infusion(
    dashboard_id: Annotated[str, Path(description="Dashboard ID")],
    request: Annotated[InfusionRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Apply design infusion directly to a dashboard (without confirm/refine flow)"""
    session_id = str(uuid.uuid4())

    try:
        obo_ws.lakeview.get(dashboard_id)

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


@router.post("/infusion/preview", response_model=InfusionResponse, operation_id="previewInfusion")
def preview_infusion(
    request: Annotated[InfusionRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Generate infusion design with AI reasoning (no apply yet)"""
    dashboard_config = None
    if request.dashboard_id:
        try:
            dashboard = obo_ws.lakeview.get(request.dashboard_id)
            if dashboard.serialized_dashboard:
                dashboard_config = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
        except Exception:
            pass

    if request.mode.value == "image":
        result, ui_settings_data = extract_design_from_image(
            contents=request.content,
            filename="uploaded_image.jpg",
            llm_client=llm_client,
        )
    else:
        if dashboard_config:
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

    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])

    extracted_data = result.get("extracted_data") or result.get("design", {})

    design = DesignExtraction(
        canvas_background_color=extracted_data.get("canvasBackgroundColor", "#FAFAFB"),
        widget_background_color=extracted_data.get("widgetBackgroundColor", "#FFFFFF"),
        widget_border_color=extracted_data.get("widgetBorderColor", "#E0E0E0"),
        font_color=extracted_data.get("fontColor", "#11171C"),
        visualization_colors=extracted_data.get("visualizationColors", ["#077A9D", "#FFAB00", "#00A972", "#FF3621", "#8BCAE7"]),
        font_family=extracted_data.get("fontFamily", "Arial"),
    )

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

    proposed_config = {
        "design": design.model_dump(),
        "ui_settings": ui_settings,
        "original_prompt": request.content,
        "previous_reasoning": reasoning,
    }

    user_id = obo_ws.current_user.me().user_name

    conv_session = db_service.create_conversation_session(
        session=db_session,
        user_id=user_id,
        dashboard_id=request.dashboard_id,
        context_type="infusion",
        status="in_progress",
        proposed_config=proposed_config,
    )

    user_content = (
        f"Apply {request.mode.value} infusion: {request.content[:100]}..."
        if len(request.content) > 100
        else request.content
    )
    db_service.add_user_message(
        session=db_session,
        session_id=conv_session.session_id,
        content=user_content,
        context_type="infusion",
        message_metadata={"mode": request.mode.value, "dashboard_id": request.dashboard_id},
    )

    db_service.add_agent_message(
        session=db_session,
        session_id=conv_session.session_id,
        content="I've analyzed your design input and prepared a theme.",
        reasoning=reasoning,
        context_type="infusion",
    )

    return InfusionResponse(
        session_id=conv_session.session_id,
        design=design,
        reasoning=reasoning,
        ui_settings=ui_settings,
        requires_confirmation=True,
    )


@router.post("/infusion/{session_id}/refine", response_model=InfusionResponse, operation_id="refineInfusion")
def refine_infusion(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[RefineRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Refine infusion with user feedback"""
    conv_session = db_service.get_conversation_session(db_session, session_id)
    if not conv_session:
        raise HTTPException(status_code=404, detail="Session not found")

    if conv_session.status == "confirmed":
        raise HTTPException(status_code=400, detail="Session already confirmed")

    prev_config = conv_session.proposed_config or {}
    prev_design = prev_config.get("design", {})
    original_prompt = prev_config.get("original_prompt", "")
    previous_reasoning = prev_config.get("previous_reasoning", "")

    dashboard_config = None
    if conv_session.dashboard_id:
        try:
            dashboard = obo_ws.lakeview.get(conv_session.dashboard_id)
            if dashboard.serialized_dashboard:
                dashboard_config = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
        except Exception:
            pass

    reasoning_data, ui_settings_data, reasoning_text = refine_design_from_feedback(
        original_prompt=original_prompt,
        feedback_prompt=request.feedback,
        previous_reasoning=previous_reasoning,
        previous_design=prev_design,
        dashboard_config=dashboard_config or {},
        llm_client=llm_client,
    )

    if "error" in reasoning_data:
        raise HTTPException(status_code=500, detail=reasoning_data["error"])

    extracted_data = reasoning_data.get("design", prev_design)

    design = DesignExtraction(
        canvas_background_color=extracted_data.get("canvasBackgroundColor") or extracted_data.get("canvas_background_color", "#FAFAFB"),
        widget_background_color=extracted_data.get("widgetBackgroundColor") or extracted_data.get("widget_background_color", "#FFFFFF"),
        widget_border_color=extracted_data.get("widgetBorderColor") or extracted_data.get("widget_border_color", "#E0E0E0"),
        font_color=extracted_data.get("fontColor") or extracted_data.get("font_color", "#11171C"),
        visualization_colors=extracted_data.get("visualizationColors") or extracted_data.get("visualization_colors", ["#077A9D", "#FFAB00", "#00A972", "#FF3621", "#8BCAE7"]),
        font_family=extracted_data.get("fontFamily") or extracted_data.get("font_family", "Arial"),
    )

    reasoning = f"""**Summary:** {reasoning_data.get('summary', '')}

**Previous Style Feedback:** {reasoning_data.get('current_style_feedback', '')}

**Refinement Reasoning:** {reasoning_data.get('reasoning', reasoning_text or '')}
"""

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

    db_service.add_user_message(
        session=db_session,
        session_id=session_id,
        content=request.feedback,
        context_type="infusion",
    )

    db_service.add_agent_message(
        session=db_session,
        session_id=session_id,
        content="Design refined based on your feedback.",
        reasoning=reasoning,
        context_type="infusion",
    )

    db_service.update_conversation_session(
        session=db_session,
        session_id=session_id,
        proposed_config={
            "design": design.model_dump(),
            "ui_settings": ui_settings,
            "original_prompt": original_prompt,
            "previous_reasoning": reasoning,
        },
    )

    return InfusionResponse(
        session_id=session_id,
        design=design,
        reasoning=reasoning,
        ui_settings=ui_settings,
        requires_confirmation=True,
    )


@router.post("/infusion/{session_id}/confirm", operation_id="confirmInfusion")
def confirm_infusion(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[ConfirmRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Confirm and apply design to dashboard"""
    conv_session = db_service.get_conversation_session(db_session, session_id)
    if not conv_session:
        raise HTTPException(status_code=404, detail="Session not found")

    if not request.apply:
        db_service.cancel_session(db_session, session_id)
        return {"success": False, "message": "Infusion cancelled"}

    if not conv_session.dashboard_id:
        raise HTTPException(status_code=400, detail="No dashboard associated with this session")

    try:
        dashboard = obo_ws.lakeview.get(conv_session.dashboard_id)
        serialized = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard

        ui_settings = (conv_session.proposed_config or {}).get("ui_settings", {})
        serialized["uiSettings"] = ui_settings

        dashboard.serialized_dashboard = json.dumps(serialized)
        obo_ws.lakeview.update(
            dashboard_id=conv_session.dashboard_id,
            dashboard=dashboard,
        )
        obo_ws.lakeview.publish(conv_session.dashboard_id)

        db_service.confirm_session(db_session, session_id)

        return {"success": True, "dashboard_id": conv_session.dashboard_id, "message": "Design applied successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to apply design: {str(e)}")
