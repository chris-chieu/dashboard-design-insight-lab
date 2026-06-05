"""
SQLModel tables for Lakebase persistence.

These tables store dashboard states, user preferences, and conversation history.
They are automatically created by SQLModel.metadata.create_all() in runtime.py.
"""

import os
from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlmodel import Field, Relationship, SQLModel, Column, JSON


# =============================================================================
# Schema Configuration
# =============================================================================

# PostgreSQL schema name for Lakebase tables (underscores for PostgreSQL compatibility).
# Configurable so multiple apps can share one Lakebase instance without clashing: each
# app owns its own schema (the app's service principal creates it). Read at import time.
DB_SCHEMA = os.getenv("DATABRICKS_DATABASE_SCHEMA", "ddil_app")


# =============================================================================
# Helper functions
# =============================================================================


def generate_uuid() -> str:
    """Generate a UUID string for default primary keys"""
    return str(uuid4())


# =============================================================================
# Dashboard States Table
# =============================================================================


class DashboardStateTable(SQLModel, table=True):
    """
    Tracks created dashboards per user.

    Stores dashboard metadata, embed URLs, and serialized configurations
    for quick retrieval and state management.
    """

    __tablename__ = "dashboard_states"
    __table_args__ = {"schema": DB_SCHEMA}

    id: str = Field(default_factory=generate_uuid, primary_key=True)
    dashboard_id: str = Field(index=True, unique=True, description="Databricks dashboard ID")
    user_id: str = Field(index=True, description="User who created/owns the dashboard")
    name: str = Field(description="Dashboard display name")
    embed_url: str | None = Field(default=None, description="Embed URL for iframe")
    dashboard_url: str | None = Field(default=None, description="Direct dashboard URL")
    genie_enabled: bool = Field(default=False, description="Whether Genie is enabled")
    table_name: str | None = Field(default=None, description="Source table (catalog.schema.table)")

    # Store complex objects as JSON
    ui_settings: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSON),
        description="Dashboard UI settings (theme, colors, etc.)",
    )
    serialized_config: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSON),
        description="Full dashboard config JSON for regeneration",
    )

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Creation timestamp")
    updated_at: datetime | None = Field(default=None, description="Last update timestamp")

    # Relationships
    conversation_sessions: list["ConversationSessionTable"] = Relationship(
        back_populates="dashboard",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


# =============================================================================
# User Preferences Table
# =============================================================================


class UserPreferenceTable(SQLModel, table=True):
    """
    Stores user preferences for the dashboard application.

    Includes theme settings, default catalog/schema, and UI state.
    """

    __tablename__ = "user_preferences"
    __table_args__ = {"schema": DB_SCHEMA}

    id: str = Field(default_factory=generate_uuid, primary_key=True)
    user_id: str = Field(index=True, unique=True, description="User identifier")

    # Theme and appearance
    default_theme: str = Field(default="light", description="light, dark, or system")
    preferred_font_family: str = Field(default="Arial", description="Preferred font family")
    sidebar_collapsed: bool = Field(default=False, description="Sidebar collapsed state")

    # Default selections
    default_catalog: str | None = Field(default=None, description="Default Unity Catalog")
    default_schema: str | None = Field(default=None, description="Default schema")

    # Recent items (stored as JSON arrays)
    recent_dashboards: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON),
        description="List of recent dashboard IDs",
    )
    recent_tables: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON),
        description="List of recent table names",
    )

    # Custom settings (extensible JSON object)
    custom_settings: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSON),
        description="Additional custom user settings",
    )

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime | None = Field(default=None)


# =============================================================================
# Conversation Session Table
# =============================================================================


class ConversationSessionTable(SQLModel, table=True):
    """
    Tracks agent-user conversation sessions.

    A session is created for each generation, infusion, or modification flow.
    It tracks the status and stores the proposed configuration.
    """

    __tablename__ = "conversation_sessions"
    __table_args__ = {"schema": DB_SCHEMA}

    id: str = Field(default_factory=generate_uuid, primary_key=True)
    session_id: str = Field(index=True, unique=True, description="Unique session identifier")
    user_id: str | None = Field(default=None, index=True, description="User ID")

    # Context
    dashboard_id: str | None = Field(
        default=None,
        foreign_key=f"{DB_SCHEMA}.dashboard_states.dashboard_id",
        index=True,
        description="Associated dashboard ID",
    )
    context_type: str = Field(
        default="generation",
        description="Type: generation, infusion, modification, metrics_discovery",
    )

    # Status
    status: str = Field(
        default="pending",
        description="Status: pending, in_progress, confirmed, cancelled",
    )

    # Proposed configuration (stored as JSON)
    proposed_config: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSON),
        description="Proposed dashboard configuration from AI",
    )

    # Session metadata
    session_metadata: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSON),
        description="Additional session metadata",
    )

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime | None = Field(default=None)

    # Relationships
    dashboard: DashboardStateTable | None = Relationship(back_populates="conversation_sessions")
    messages: list["ConversationMessageTable"] = Relationship(
        back_populates="session",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


# =============================================================================
# Conversation Message Table
# =============================================================================


class ConversationMessageTable(SQLModel, table=True):
    """
    Stores individual messages in a conversation session.

    Each message has a role (user or agent), content, and optional reasoning.
    """

    __tablename__ = "conversation_messages"
    __table_args__ = {"schema": DB_SCHEMA}

    id: str = Field(default_factory=generate_uuid, primary_key=True)
    session_id: str = Field(
        foreign_key=f"{DB_SCHEMA}.conversation_sessions.session_id",
        index=True,
        description="Parent session ID",
    )

    # Message content
    role: str = Field(description="Role: user or agent")
    content: str = Field(description="Message content")
    reasoning: str | None = Field(default=None, description="Agent's reasoning (for agent messages)")

    # Context
    context_type: str = Field(
        default="generation",
        description="Type: generation, infusion, modification, metrics_discovery",
    )

    # Message metadata
    message_metadata: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSON),
        description="Additional message metadata",
    )

    # Timestamp
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    # Relationship
    session: ConversationSessionTable | None = Relationship(back_populates="messages")


# =============================================================================
# Export all tables
# =============================================================================

__all__ = [
    "DB_SCHEMA",
    "DashboardStateTable",
    "UserPreferenceTable",
    "ConversationSessionTable",
    "ConversationMessageTable",
]
