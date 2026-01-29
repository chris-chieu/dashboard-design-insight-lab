"""
Database service layer for CRUD operations on SQLModel tables.

Provides functions for managing dashboard states, user preferences,
and conversation history in Lakebase.
"""

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlmodel import Session, select

from ..db_tables import (
    ConversationMessageTable,
    ConversationSessionTable,
    DashboardStateTable,
    UserPreferenceTable,
)


# =============================================================================
# Dashboard State Operations
# =============================================================================


def get_dashboard_state(session: Session, dashboard_id: str) -> DashboardStateTable | None:
    """Get a dashboard state by dashboard ID"""
    statement = select(DashboardStateTable).where(
        DashboardStateTable.dashboard_id == dashboard_id
    )
    return session.exec(statement).first()


def get_user_dashboards(session: Session, user_id: str) -> list[DashboardStateTable]:
    """Get all dashboards for a user"""
    statement = (
        select(DashboardStateTable)
        .where(DashboardStateTable.user_id == user_id)
        .order_by(DashboardStateTable.created_at.desc())
    )
    return list(session.exec(statement).all())


def create_dashboard_state(
    session: Session,
    dashboard_id: str,
    user_id: str,
    name: str,
    embed_url: str | None = None,
    dashboard_url: str | None = None,
    genie_enabled: bool = False,
    table_name: str | None = None,
    ui_settings: dict[str, Any] | None = None,
    serialized_config: dict[str, Any] | None = None,
) -> DashboardStateTable:
    """Create a new dashboard state"""
    dashboard = DashboardStateTable(
        dashboard_id=dashboard_id,
        user_id=user_id,
        name=name,
        embed_url=embed_url,
        dashboard_url=dashboard_url,
        genie_enabled=genie_enabled,
        table_name=table_name,
        ui_settings=ui_settings,
        serialized_config=serialized_config,
    )
    session.add(dashboard)
    session.commit()
    session.refresh(dashboard)
    return dashboard


def update_dashboard_state(
    session: Session,
    dashboard_id: str,
    **updates: Any,
) -> DashboardStateTable | None:
    """Update a dashboard state by dashboard ID"""
    dashboard = get_dashboard_state(session, dashboard_id)
    if not dashboard:
        return None

    for key, value in updates.items():
        if hasattr(dashboard, key):
            setattr(dashboard, key, value)

    dashboard.updated_at = datetime.utcnow()
    session.add(dashboard)
    session.commit()
    session.refresh(dashboard)
    return dashboard


def delete_dashboard_state(session: Session, dashboard_id: str) -> bool:
    """Delete a dashboard state by dashboard ID"""
    dashboard = get_dashboard_state(session, dashboard_id)
    if not dashboard:
        return False

    session.delete(dashboard)
    session.commit()
    return True


def get_or_create_dashboard_state(
    session: Session,
    dashboard_id: str,
    user_id: str,
    name: str,
    embed_url: str | None = None,
    dashboard_url: str | None = None,
    genie_enabled: bool = False,
    table_name: str | None = None,
    ui_settings: dict[str, Any] | None = None,
    serialized_config: dict[str, Any] | None = None,
) -> tuple[DashboardStateTable, bool]:
    """
    Get an existing dashboard state or create a new one.
    
    This is useful when loading external dashboards that may not exist
    in our tracking table yet.
    
    Args:
        session: Database session
        dashboard_id: Databricks dashboard ID
        user_id: User who is accessing/owns the dashboard
        name: Dashboard display name
        embed_url: Embed URL for iframe
        dashboard_url: Direct dashboard URL
        genie_enabled: Whether Genie is enabled
        table_name: Source table (catalog.schema.table)
        ui_settings: Dashboard UI settings
        serialized_config: Full dashboard config
        
    Returns:
        Tuple of (DashboardStateTable, created) where created is True if new
    """
    # Check if dashboard already exists
    existing = get_dashboard_state(session, dashboard_id)
    if existing:
        # Optionally update some fields (like serialized_config) on access
        if serialized_config is not None:
            existing.serialized_config = serialized_config
        if ui_settings is not None:
            existing.ui_settings = ui_settings
        existing.updated_at = datetime.utcnow()
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing, False
    
    # Create new dashboard state
    dashboard = create_dashboard_state(
        session=session,
        dashboard_id=dashboard_id,
        user_id=user_id,
        name=name,
        embed_url=embed_url,
        dashboard_url=dashboard_url,
        genie_enabled=genie_enabled,
        table_name=table_name,
        ui_settings=ui_settings,
        serialized_config=serialized_config,
    )
    return dashboard, True


# =============================================================================
# User Preference Operations
# =============================================================================


def get_user_preferences(session: Session, user_id: str) -> UserPreferenceTable | None:
    """Get user preferences by user ID"""
    statement = select(UserPreferenceTable).where(UserPreferenceTable.user_id == user_id)
    return session.exec(statement).first()


def get_or_create_user_preferences(session: Session, user_id: str) -> UserPreferenceTable:
    """Get user preferences, creating defaults if not found"""
    preferences = get_user_preferences(session, user_id)
    if not preferences:
        preferences = UserPreferenceTable(user_id=user_id)
        session.add(preferences)
        session.commit()
        session.refresh(preferences)
    return preferences


def update_user_preferences(
    session: Session,
    user_id: str,
    **updates: Any,
) -> UserPreferenceTable:
    """Update user preferences, creating if not found"""
    preferences = get_or_create_user_preferences(session, user_id)

    for key, value in updates.items():
        if hasattr(preferences, key) and key not in ("id", "user_id", "created_at"):
            setattr(preferences, key, value)

    preferences.updated_at = datetime.utcnow()
    session.add(preferences)
    session.commit()
    session.refresh(preferences)
    return preferences


def add_recent_dashboard(
    session: Session,
    user_id: str,
    dashboard_id: str,
    max_recent: int = 10,
) -> UserPreferenceTable:
    """Add a dashboard to user's recent list"""
    preferences = get_or_create_user_preferences(session, user_id)

    # Remove if already exists, then add to front
    recent = [d for d in preferences.recent_dashboards if d != dashboard_id]
    recent.insert(0, dashboard_id)

    # Limit size
    preferences.recent_dashboards = recent[:max_recent]
    preferences.updated_at = datetime.utcnow()

    session.add(preferences)
    session.commit()
    session.refresh(preferences)
    return preferences


def add_recent_table(
    session: Session,
    user_id: str,
    table_name: str,
    max_recent: int = 10,
) -> UserPreferenceTable:
    """Add a table to user's recent list"""
    preferences = get_or_create_user_preferences(session, user_id)

    # Remove if already exists, then add to front
    recent = [t for t in preferences.recent_tables if t != table_name]
    recent.insert(0, table_name)

    # Limit size
    preferences.recent_tables = recent[:max_recent]
    preferences.updated_at = datetime.utcnow()

    session.add(preferences)
    session.commit()
    session.refresh(preferences)
    return preferences


# =============================================================================
# Conversation Session Operations
# =============================================================================


def generate_session_id() -> str:
    """Generate a unique session ID"""
    return str(uuid4())


def get_conversation_session(
    session: Session,
    session_id: str,
) -> ConversationSessionTable | None:
    """Get a conversation session by session ID"""
    statement = select(ConversationSessionTable).where(
        ConversationSessionTable.session_id == session_id
    )
    return session.exec(statement).first()


def get_user_sessions(
    session: Session,
    user_id: str,
    context_type: str | None = None,
    status: str | None = None,
) -> list[ConversationSessionTable]:
    """Get conversation sessions for a user with optional filters"""
    statement = select(ConversationSessionTable).where(
        ConversationSessionTable.user_id == user_id
    )

    if context_type:
        statement = statement.where(ConversationSessionTable.context_type == context_type)

    if status:
        statement = statement.where(ConversationSessionTable.status == status)

    statement = statement.order_by(ConversationSessionTable.created_at.desc())
    return list(session.exec(statement).all())


def get_dashboard_sessions(
    session: Session,
    dashboard_id: str,
) -> list[ConversationSessionTable]:
    """Get all conversation sessions for a dashboard"""
    statement = (
        select(ConversationSessionTable)
        .where(ConversationSessionTable.dashboard_id == dashboard_id)
        .order_by(ConversationSessionTable.created_at.desc())
    )
    return list(session.exec(statement).all())


def create_conversation_session(
    session: Session,
    user_id: str | None = None,
    dashboard_id: str | None = None,
    context_type: str = "generation",
    status: str = "pending",
    proposed_config: dict[str, Any] | None = None,
    session_metadata: dict[str, Any] | None = None,
) -> ConversationSessionTable:
    """Create a new conversation session"""
    conv_session = ConversationSessionTable(
        session_id=generate_session_id(),
        user_id=user_id,
        dashboard_id=dashboard_id,
        context_type=context_type,
        status=status,
        proposed_config=proposed_config,
        session_metadata=session_metadata,
    )
    session.add(conv_session)
    session.commit()
    session.refresh(conv_session)
    return conv_session


def update_conversation_session(
    session: Session,
    session_id: str,
    **updates: Any,
) -> ConversationSessionTable | None:
    """Update a conversation session"""
    conv_session = get_conversation_session(session, session_id)
    if not conv_session:
        return None

    for key, value in updates.items():
        if hasattr(conv_session, key) and key not in ("id", "session_id", "created_at"):
            setattr(conv_session, key, value)

    conv_session.updated_at = datetime.utcnow()
    session.add(conv_session)
    session.commit()
    session.refresh(conv_session)
    return conv_session


def confirm_session(session: Session, session_id: str) -> ConversationSessionTable | None:
    """Mark a session as confirmed"""
    return update_conversation_session(session, session_id, status="confirmed")


def cancel_session(session: Session, session_id: str) -> ConversationSessionTable | None:
    """Mark a session as cancelled"""
    return update_conversation_session(session, session_id, status="cancelled")


def delete_conversation_session(session: Session, session_id: str) -> bool:
    """Delete a conversation session and its messages"""
    conv_session = get_conversation_session(session, session_id)
    if not conv_session:
        return False

    session.delete(conv_session)
    session.commit()
    return True


# =============================================================================
# Conversation Message Operations
# =============================================================================


def get_session_messages(
    session: Session,
    session_id: str,
) -> list[ConversationMessageTable]:
    """Get all messages for a conversation session"""
    statement = (
        select(ConversationMessageTable)
        .where(ConversationMessageTable.session_id == session_id)
        .order_by(ConversationMessageTable.timestamp.asc())
    )
    return list(session.exec(statement).all())


def add_message(
    session: Session,
    session_id: str,
    role: str,
    content: str,
    reasoning: str | None = None,
    context_type: str = "generation",
    message_metadata: dict[str, Any] | None = None,
) -> ConversationMessageTable:
    """Add a message to a conversation session"""
    message = ConversationMessageTable(
        session_id=session_id,
        role=role,
        content=content,
        reasoning=reasoning,
        context_type=context_type,
        message_metadata=message_metadata,
    )
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def add_user_message(
    session: Session,
    session_id: str,
    content: str,
    context_type: str = "generation",
    message_metadata: dict[str, Any] | None = None,
) -> ConversationMessageTable:
    """Add a user message to a conversation session"""
    return add_message(
        session=session,
        session_id=session_id,
        role="user",
        content=content,
        context_type=context_type,
        message_metadata=message_metadata,
    )


def add_agent_message(
    session: Session,
    session_id: str,
    content: str,
    reasoning: str | None = None,
    context_type: str = "generation",
    message_metadata: dict[str, Any] | None = None,
) -> ConversationMessageTable:
    """Add an agent message to a conversation session"""
    return add_message(
        session=session,
        session_id=session_id,
        role="agent",
        content=content,
        reasoning=reasoning,
        context_type=context_type,
        message_metadata=message_metadata,
    )


# =============================================================================
# Utility Functions
# =============================================================================


def cleanup_old_sessions(
    session: Session,
    user_id: str,
    days_old: int = 30,
    status: str | None = None,
) -> int:
    """
    Clean up old conversation sessions for a user.

    Args:
        session: Database session
        user_id: User ID to clean up
        days_old: Delete sessions older than this many days
        status: Only delete sessions with this status (None = all)

    Returns:
        Number of sessions deleted
    """
    from datetime import timedelta

    cutoff = datetime.utcnow() - timedelta(days=days_old)

    statement = select(ConversationSessionTable).where(
        ConversationSessionTable.user_id == user_id,
        ConversationSessionTable.created_at < cutoff,
    )

    if status:
        statement = statement.where(ConversationSessionTable.status == status)

    old_sessions = session.exec(statement).all()
    count = len(old_sessions)

    for conv_session in old_sessions:
        session.delete(conv_session)

    session.commit()
    return count
