import json
import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from typing import Annotated

from databricks.sdk import WorkspaceClient
from sqlmodel import Session as DBSession

from ..models import (
    AgentResponse,
    RefineRequest,
    ConfirmRequest,
    ContextTraceEntry,
)
from ..dependencies import get_obo_ws, get_llm_client, get_session
from ..services import db_service
from ..services.column_extraction import extract_columns_metadata

USE_LANGGRAPH_MODIFICATION = os.getenv("USE_LANGGRAPH_MODIFICATION", "false").lower() == "true"

if USE_LANGGRAPH_MODIFICATION:
    from ..services.dashboard_modification import (
        analyze_modification_request,
        refine_modification_request,
        confirm_modification as langgraph_confirm_modification,
    )
else:
    from ..services.dashboard_modification_legacy import (
        analyze_modification_request,
        refine_modification_request,
        apply_modifications,
    )

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/modify", response_model=AgentResponse, operation_id="modifyDashboard")
def modify_dashboard(
    dashboard_id: Annotated[str, Query(description="Dashboard ID to modify")],
    prompt: Annotated[str, Body(embed=True, description="Modification request")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Generate modification plan with AI reasoning (no apply yet)"""
    try:
        dashboard = obo_ws.lakeview.get(dashboard_id)
        serialized = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Dashboard not found: {str(e)}")

    columns_metadata = extract_columns_metadata(obo_ws, serialized)

    logger.info(f"Modification request: '{prompt[:100]}...' with {len(columns_metadata)} columns available")
    if columns_metadata:
        logger.info(f"Available columns for LLM: {[c['name'] for c in columns_metadata[:20]]}{'...' if len(columns_metadata) > 20 else ''}")
    else:
        logger.warning("No columns extracted - LLM will have limited context")

    if USE_LANGGRAPH_MODIFICATION:
        result = analyze_modification_request(
            prompt=prompt,
            dashboard_config=serialized,
            llm_client=llm_client,
            columns_metadata=columns_metadata,
        )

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
                "modifications": {"add": [], "remove": [], "modify": []},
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
        modification_plan, reasoning = analyze_modification_request(
            prompt=prompt,
            dashboard_config=serialized,
            llm_client=llm_client,
            columns_metadata=columns_metadata if columns_metadata else None,
        )

        if "error" in modification_plan:
            raise HTTPException(status_code=500, detail=modification_plan["error"])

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


@router.post("/modify/{session_id}/refine", response_model=AgentResponse, operation_id="refineModification")
def refine_modification_endpoint(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[RefineRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Refine modification with user feedback"""
    conv_session = db_service.get_conversation_session(db_session, session_id)
    if not conv_session:
        raise HTTPException(status_code=404, detail="Session not found")

    if conv_session.status == "confirmed":
        raise HTTPException(status_code=400, detail="Session already confirmed")

    prev_config = conv_session.proposed_config or {}

    if USE_LANGGRAPH_MODIFICATION:
        langgraph_session_id = prev_config.get("langgraph_session_id")
        if not langgraph_session_id:
            raise HTTPException(status_code=400, detail="LangGraph session not found")

        result = refine_modification_request(
            feedback=request.feedback,
            thread_id=langgraph_session_id,
            llm_client=llm_client,
        )

        prev_config["langgraph_session_id"] = result.get("session_id", langgraph_session_id)
        db_service.update_conversation_session(
            session=db_session,
            session_id=session_id,
            proposed_config=prev_config,
        )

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


@router.post("/modify/{session_id}/confirm", operation_id="confirmModification")
def confirm_modification_endpoint(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[ConfirmRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Confirm and apply modifications to dashboard"""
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
            modification_plan = proposed_config.get("modification_plan", {})
            current_config = proposed_config.get("current_config", {})

            if not current_config:
                raise HTTPException(status_code=400, detail="No dashboard configuration in session")

            updated_config = apply_modifications(
                dashboard_config=current_config,
                modification_plan=modification_plan,
            )

        dashboard = obo_ws.lakeview.get(conv_session.dashboard_id)
        dashboard.serialized_dashboard = json.dumps(updated_config)
        obo_ws.lakeview.update(
            dashboard_id=conv_session.dashboard_id,
            dashboard=dashboard,
        )
        obo_ws.lakeview.publish(conv_session.dashboard_id)

        db_service.confirm_session(db_session, session_id)

        return {
            "success": True,
            "dashboard_id": conv_session.dashboard_id,
            "message": "Modifications applied successfully",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to apply modifications: {str(e)}")
