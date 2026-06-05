import asyncio
import json
import os
import threading
import uuid

from fastapi import APIRouter, Depends, HTTPException, Path, Body
from fastapi.responses import StreamingResponse
from typing import Annotated

from databricks.sdk import WorkspaceClient
from sqlmodel import Session as DBSession

from ..config import conf
from ..models import (
    DashboardCreateResponse,
    AgentResponse,
    ContextTraceEntry,
    WidgetSuggestion,
    WidgetType,
    GenerateDashboardRequest,
    RefineRequest,
    ConfirmRequest,
)
from ..dependencies import get_obo_ws, get_llm_client, get_session, get_user_id
from ..services import db_service
from ..services.ai_dashboard_generator import generate_dashboard_background
from ..services.dashboard_generation import generate_dashboard_react
from ..services.dashboard_manager import DashboardManager

# When true, /generate uses the ReAct agent that probes the real data before
# choosing widgets (mirrors USE_LANGGRAPH_MODIFICATION). Default off -> legacy single-shot.
USE_REACT_GENERATION = os.getenv("USE_REACT_GENERATION", "false").lower() == "true"

router = APIRouter()


_WIDGET_TYPE_MAP = {
    "counter": WidgetType.COUNTER,
    "filter": WidgetType.FILTER,
    "table": WidgetType.TABLE,
    "bar": WidgetType.BAR_CHART,
    "bar_chart": WidgetType.BAR_CHART,
    "line": WidgetType.LINE_CHART,
    "line_chart": WidgetType.LINE_CHART,
    "pie": WidgetType.PIE_CHART,
    "pie_chart": WidgetType.PIE_CHART,
    "pivot": WidgetType.PIVOT,
    "text": WidgetType.TEXT,
}


def _classify_widget_type(label: str) -> WidgetType:
    lower = label.lower()
    for key, wtype in _WIDGET_TYPE_MAP.items():
        if key in lower:
            return wtype
    return WidgetType.UNKNOWN


def _is_metric_view(table_info) -> bool:
    if not table_info.columns:
        return False
    for col in table_info.columns:
        type_json = getattr(col, "type_json", None)
        if not type_json:
            continue
        try:
            data = json.loads(type_json) if isinstance(type_json, str) else type_json
            if data.get("metadata", {}).get("metric_view.type") == "measure":
                return True
        except Exception:
            continue
    return False


def _column_types_payload(table_info) -> list[dict]:
    payload = []
    if not table_info.columns:
        return payload
    for col in table_info.columns:
        is_measure = False
        type_name = col.type_name if hasattr(col, "type_name") and col.type_name else (col.type_text if hasattr(col, "type_text") else "STRING")
        type_json = getattr(col, "type_json", None)
        if type_json:
            try:
                data = json.loads(type_json) if isinstance(type_json, str) else type_json
                if data.get("metadata", {}).get("metric_view.type") == "measure":
                    is_measure = True
            except Exception:
                pass
        payload.append(
            {
                "name": col.name,
                "type": str(type_name).lower() if type_name else "string",
                "is_measure": is_measure,
            }
        )
    return payload


def _build_dataset(table_name: str, is_metric_view: bool) -> dict:
    catalog, schema, table = table_name.split(".")
    dataset_name = uuid.uuid4().hex[:8]
    dataset = {
        "name": dataset_name,
        "displayName": table,
    }
    if is_metric_view:
        dataset["asset_name"] = table_name
    else:
        dataset["queryLines"] = [f"SELECT * FROM `{catalog}`.`{schema}`.`{table}`"]
    return dataset


def _sse(event: str, data: dict) -> str:
    """Format a Server-Sent Events frame."""
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _prepare_generation(request, obo_ws, db_session, user_id):
    """Validate the table, create the conversation session + user message, build the dataset/manager.

    Shared by the blocking and streaming endpoints. ``user_id`` is the signed-in user.
    """
    parts = request.table_name.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=400, detail="table_name must be in format catalog.schema.table")

    try:
        table_info = obo_ws.tables.get(full_name=request.table_name)
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Table not found: {str(e)}")

    columns = [col.name for col in table_info.columns] if table_info.columns else []
    columns_types = _column_types_payload(table_info)
    is_metric_view = _is_metric_view(table_info)

    conv_session = db_service.create_conversation_session(
        session=db_session,
        user_id=user_id,
        context_type="generation",
        status="in_progress",
        proposed_config={"table_name": request.table_name, "columns": columns},
    )
    db_service.add_user_message(
        session=db_session,
        session_id=conv_session.session_id,
        content=request.prompt,
        context_type="generation",
        message_metadata={"table_name": request.table_name, "columns": columns},
    )

    dataset = _build_dataset(request.table_name, is_metric_view)
    manager = DashboardManager(
        workspace_client=obo_ws,
        warehouse_id=conf.databricks.warehouse_id,
        parent_path=conf.databricks.dashboard_parent_path,
    )
    return columns, columns_types, is_metric_view, conv_session, dataset, manager


def _run_generation(
    request, columns, columns_types, is_metric_view, conv_session, dataset, manager,
    obo_ws, llm_client, on_event=None,
):
    """Run the active generator (ReAct or legacy). ``on_event`` streams live trace entries (ReAct only)."""
    if USE_REACT_GENERATION:
        return generate_dashboard_react(
            prompt=request.prompt,
            all_columns=columns,
            columns_types=columns_types,
            dataset=dataset,
            is_metric_view=is_metric_view,
            table_name=request.table_name,
            workspace_client=obo_ws,
            warehouse_id=conf.databricks.warehouse_id,
            llm_client=llm_client,
            dashboard_manager=manager,
            infusion_data=request.infusion_data,
            create_dashboard=False,
            on_event=on_event,
        )
    return generate_dashboard_background(
        session_id=conv_session.session_id,
        prompt=request.prompt,
        all_columns=columns,
        columns_types=columns_types,
        dataset_value=dataset["name"],
        dataset=dataset,
        llm_client=llm_client,
        dashboard_manager=manager,
        progress_callback=None,
        infusion_data=request.infusion_data,
        create_dashboard=False,
    )


def _finalize_generation(result, request, columns, conv_session, db_session):
    """Persist the agent message + staged config and assemble the response payload fields."""
    reasoning = result.get("reasoning", "Dashboard plan ready for review.")
    widgets_created = result.get("widgets_created", [])
    widgets = [
        WidgetSuggestion(widget_type=_classify_widget_type(label), title=label, reason=None)
        for label in widgets_created
    ]
    proposed_config = {
        "table_name": request.table_name,
        "columns": columns,
        "dashboard_name": result["dashboard_name"],
        "widgets_created": widgets_created,
        "dashboard_config": result.get("dashboard_config"),
        "infusion_data": request.infusion_data,
    }
    db_service.add_agent_message(
        session=db_session,
        session_id=conv_session.session_id,
        content="Dashboard plan ready. Confirm to create it.",
        reasoning=reasoning,
        context_type="generation",
    )
    db_service.update_conversation_session(
        session=db_session,
        session_id=conv_session.session_id,
        proposed_config=proposed_config,
    )
    context_trace = [
        ContextTraceEntry(**entry)
        for entry in result.get("context_trace", [])
        if isinstance(entry, dict)
    ]
    summary = f"Plan ready: '{result['dashboard_name']}' with {len(widgets_created)} widgets"
    return reasoning, widgets, summary, proposed_config, context_trace


@router.post("/generate", response_model=AgentResponse, operation_id="generateDashboard")
def generate_dashboard(
    request: Annotated[GenerateDashboardRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
    user_id: Annotated[str, Depends(get_user_id)],
):
    """Run AI analysis and stage a dashboard config (no creation yet)."""
    columns, columns_types, is_metric_view, conv_session, dataset, manager = _prepare_generation(
        request, obo_ws, db_session, user_id
    )

    result = _run_generation(
        request, columns, columns_types, is_metric_view, conv_session, dataset, manager, obo_ws, llm_client
    )

    if result.get("status") != "success":
        error_message = result.get("error_message") or result.get("error") or "Dashboard generation failed"
        raise HTTPException(status_code=500, detail=error_message)

    reasoning, widgets, summary, proposed_config, context_trace = _finalize_generation(
        result, request, columns, conv_session, db_session
    )

    return AgentResponse(
        reasoning=reasoning,
        proposed_result=proposed_config,
        requires_confirmation=True,
        widgets=widgets,
        summary=summary,
        session_id=conv_session.session_id,
        context_trace=context_trace,
    )


@router.post("/generate/stream", operation_id="generateDashboardStream")
async def generate_dashboard_stream(
    request: Annotated[GenerateDashboardRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
    db_session: Annotated[DBSession, Depends(get_session)],
    user_id: Annotated[str, Depends(get_user_id)],
):
    """Stream the agent's reason/act/observe steps live via Server-Sent Events.

    The (synchronous) generator runs in a worker thread and pushes each trace entry
    into an asyncio queue; the streaming generator drains it. A terminal ``done``
    event carries the same payload as ``/generate`` so the UI can move to review.
    """
    columns, columns_types, is_metric_view, conv_session, dataset, manager = _prepare_generation(
        request, obo_ws, db_session, user_id
    )

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def on_event(entry):
        loop.call_soon_threadsafe(queue.put_nowait, ("step", entry))

    def run():
        try:
            res = _run_generation(
                request, columns, columns_types, is_metric_view, conv_session, dataset, manager,
                obo_ws, llm_client, on_event=on_event,
            )
            loop.call_soon_threadsafe(queue.put_nowait, ("result", res))
        except Exception as e:  # noqa: BLE001 - surface as an SSE error event
            loop.call_soon_threadsafe(queue.put_nowait, ("error", str(e)))

    async def event_stream():
        yield _sse("session", {"session_id": conv_session.session_id})
        threading.Thread(target=run, daemon=True).start()

        while True:
            kind, payload = await queue.get()
            if kind == "step":
                yield _sse("step", payload)
            elif kind == "error":
                yield _sse("error", {"detail": payload})
                return
            elif kind == "result":
                result = payload
                if result.get("status") != "success":
                    msg = result.get("error_message") or result.get("error") or "Dashboard generation failed"
                    yield _sse("error", {"detail": msg})
                    return
                reasoning, widgets, summary, proposed_config, context_trace = _finalize_generation(
                    result, request, columns, conv_session, db_session
                )
                yield _sse(
                    "done",
                    {
                        "session_id": conv_session.session_id,
                        "reasoning": reasoning,
                        "widgets": [w.model_dump() for w in widgets],
                        "summary": summary,
                        "proposed_result": proposed_config,
                        "context_trace": [c.model_dump() for c in context_trace],
                    },
                )
                return

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/generate/{session_id}/refine", response_model=AgentResponse, operation_id="refineGeneration")
def refine_generation(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[RefineRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Acknowledge refinement feedback. Use /api/modify after confirming for actual changes."""
    conv_session = db_service.get_conversation_session(db_session, session_id)
    if not conv_session:
        raise HTTPException(status_code=404, detail="Session not found")

    if conv_session.status == "confirmed":
        raise HTTPException(status_code=400, detail="Session already confirmed")

    db_service.add_user_message(
        session=db_session,
        session_id=session_id,
        content=request.feedback,
        context_type="generation",
    )

    reasoning = (
        f'Noted your feedback: "{request.feedback}". '
        "Confirm the current plan to create the dashboard, then iterate via the modify flow."
    )

    db_service.add_agent_message(
        session=db_session,
        session_id=session_id,
        content="Feedback noted.",
        reasoning=reasoning,
        context_type="generation",
    )

    return AgentResponse(
        reasoning=reasoning,
        proposed_result=conv_session.proposed_config,
        requires_confirmation=True,
        summary="Feedback noted. Confirm to create, then refine via /modify.",
        session_id=session_id,
    )


@router.post("/generate/{session_id}/confirm", response_model=DashboardCreateResponse, operation_id="confirmGeneration")
def confirm_generation(
    session_id: Annotated[str, Path(description="Session ID")],
    request: Annotated[ConfirmRequest, Body()],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    db_session: Annotated[DBSession, Depends(get_session)],
    user_id: Annotated[str, Depends(get_user_id)],
):
    """Confirm: create the dashboard from the staged config. Cancel: just drop the session."""
    conv_session = db_service.get_conversation_session(db_session, session_id)
    if not conv_session:
        raise HTTPException(status_code=404, detail="Session not found")

    if not request.apply:
        db_service.cancel_session(db_session, session_id)
        raise HTTPException(status_code=200, detail="Generation cancelled")

    config = conv_session.proposed_config or {}
    dashboard_config = config.get("dashboard_config")
    dashboard_name = config.get("dashboard_name")

    if not dashboard_config or not dashboard_name:
        raise HTTPException(
            status_code=400,
            detail="Session has no staged dashboard config. Run /generate first.",
        )

    manager = DashboardManager(
        workspace_client=obo_ws,
        warehouse_id=conf.databricks.warehouse_id,
        parent_path=conf.databricks.dashboard_parent_path,
    )

    try:
        dashboard_id = manager.create_dashboard(dashboard_config, dashboard_name)
        embed_url = manager.get_embed_url(dashboard_id)
        workspace_url = obo_ws.config.host
        dashboard_url = f"{workspace_url}/dashboardsv3/{dashboard_id}"
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create dashboard: {str(e)}")

    db_service.get_or_create_dashboard_state(
        session=db_session,
        dashboard_id=dashboard_id,
        user_id=user_id,
        name=dashboard_name,
        embed_url=embed_url,
        dashboard_url=dashboard_url,
        table_name=config.get("table_name"),
        serialized_config=dashboard_config,
    )
    db_service.update_conversation_session(
        session=db_session,
        session_id=session_id,
        status="confirmed",
        dashboard_id=dashboard_id,
    )

    messages = db_service.get_session_messages(db_session, session_id)
    latest_reasoning = next((m.reasoning for m in reversed(messages) if m.reasoning), None)

    return DashboardCreateResponse(
        dashboard_id=dashboard_id,
        name=dashboard_name,
        embed_url=embed_url or "",
        dashboard_url=dashboard_url or "",
        widgets_created=config.get("widgets_created", []),
        reasoning=latest_reasoning,
    )
