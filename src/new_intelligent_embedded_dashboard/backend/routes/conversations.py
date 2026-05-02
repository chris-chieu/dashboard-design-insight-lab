from fastapi import APIRouter, Depends, HTTPException, Path
from typing import Annotated

from databricks.sdk import WorkspaceClient
from sqlmodel import Session as DBSession

from ..models import (
    ConversationSession,
    ConversationMessage,
    ConversationRole,
    ContextType,
    SessionStatus,
)
from ..dependencies import get_obo_ws, get_session
from ..services import db_service

router = APIRouter()


@router.get("/conversations/{session_id}", response_model=ConversationSession, operation_id="getConversation")
def get_conversation(
    session_id: Annotated[str, Path(description="Session ID")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    db_session: Annotated[DBSession, Depends(get_session)],
):
    """Get conversation history for a session"""
    conv_session = db_service.get_conversation_session(db_session, session_id)
    if not conv_session:
        raise HTTPException(status_code=404, detail="Session not found")

    current_user = obo_ws.current_user.me().user_name
    if conv_session.user_id and conv_session.user_id != current_user:
        raise HTTPException(status_code=403, detail="Access denied")

    message_rows = db_service.get_session_messages(db_session, session_id)
    messages = [
        ConversationMessage(
            id=row.id,
            role=ConversationRole(row.role),
            content=row.content,
            reasoning=row.reasoning,
            timestamp=row.timestamp,
            context_type=ContextType(row.context_type),
            metadata=row.message_metadata,
        )
        for row in message_rows
    ]

    return ConversationSession(
        session_id=conv_session.session_id,
        user_id=conv_session.user_id,
        messages=messages,
        dashboard_id=conv_session.dashboard_id,
        status=SessionStatus(conv_session.status),
        context_type=ContextType(conv_session.context_type),
        created_at=conv_session.created_at,
        updated_at=conv_session.updated_at,
        proposed_config=conv_session.proposed_config,
        session_metadata=conv_session.session_metadata,
    )
