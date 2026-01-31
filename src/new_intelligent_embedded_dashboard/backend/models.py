from pydantic import BaseModel, Field
from typing import Any, Literal
from datetime import datetime
from enum import Enum

from .. import __version__


# =============================================================================
# Base Models
# =============================================================================


class VersionOut(BaseModel):
    version: str

    @classmethod
    def from_metadata(cls):
        return cls(version=__version__)


# =============================================================================
# Enums
# =============================================================================


class ConversationRole(str, Enum):
    """Role in a conversation"""

    USER = "user"
    AGENT = "agent"


class ContextType(str, Enum):
    """Type of conversation context"""

    GENERATION = "generation"
    INFUSION = "infusion"
    MODIFICATION = "modification"
    METRICS_DISCOVERY = "metrics_discovery"


class SessionStatus(str, Enum):
    """Status of a conversation session"""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class InfusionMode(str, Enum):
    """Mode for design infusion"""

    IMAGE = "image"
    PROMPT = "prompt"


class WidgetType(str, Enum):
    """Types of dashboard widgets"""

    COUNTER = "counter"
    FILTER = "filter"
    TABLE = "table"
    BAR_CHART = "bar_chart"
    LINE_CHART = "line_chart"
    PIE_CHART = "pie_chart"
    PIVOT = "pivot"
    TEXT = "text"
    UNKNOWN = "unknown"


class AggregationType(str, Enum):
    """Aggregation types for widgets"""

    COUNT = "COUNT"
    SUM = "SUM"
    AVG = "AVG"
    MAX = "MAX"
    MIN = "MIN"
    NONE = "NONE"


# =============================================================================
# Table & Column Models
# =============================================================================


class ColumnInfo(BaseModel):
    """Information about a single column in a table"""

    name: str = Field(..., description="Column name")
    data_type: str = Field(..., description="Data type (e.g., STRING, INT, TIMESTAMP)")
    comment: str | None = Field(None, description="Column description/comment")
    is_measure: bool = Field(False, description="Whether this is a measure column (for metric views)")


class TableInfo(BaseModel):
    """Basic table information for listing"""

    catalog: str = Field(..., description="Unity Catalog name")
    schema_name: str = Field(..., alias="schema", description="Schema name")
    table: str = Field(..., description="Table name")
    table_type: str | None = Field(None, description="Table type (e.g., MANAGED, EXTERNAL, VIEW)")
    user_has_permission: bool = Field(True, description="Whether user has permission to access")

    class Config:
        populate_by_name = True

    @property
    def full_name(self) -> str:
        """Return full three-part table name"""
        return f"{self.catalog}.{self.schema_name}.{self.table}"


class TableMetadata(BaseModel):
    """Detailed table metadata including columns"""

    catalog: str = Field(..., description="Unity Catalog name")
    schema_name: str = Field(..., alias="schema", description="Schema name")
    table: str = Field(..., description="Table name")
    table_description: str | None = Field(None, description="Table description/comment")
    columns: list[ColumnInfo] = Field(default_factory=list, description="List of columns")
    is_metric_view: bool = Field(False, description="Whether this is a metric view")
    row_count: int | None = Field(None, description="Approximate row count if available")

    class Config:
        populate_by_name = True

    @property
    def full_name(self) -> str:
        """Return full three-part table name"""
        return f"{self.catalog}.{self.schema_name}.{self.table}"

    @property
    def column_names(self) -> list[str]:
        """Return list of column names"""
        return [col.name for col in self.columns]


# =============================================================================
# Dashboard Models
# =============================================================================


class ThemeColors(BaseModel):
    """Theme color configuration"""

    light: str = Field("#FFFFFF", description="Light mode color")
    dark: str | None = Field(None, description="Dark mode color")


class DashboardTheme(BaseModel):
    """Dashboard UI theme settings"""

    canvas_background_color: ThemeColors = Field(
        default_factory=lambda: ThemeColors(light="#FAFAFB", dark="#1F272D")
    )
    widget_background_color: ThemeColors = Field(
        default_factory=lambda: ThemeColors(light="#FFFFFF", dark="#11171C")
    )
    widget_border_color: ThemeColors = Field(default_factory=lambda: ThemeColors(light="#E0E0E0"))
    font_color: ThemeColors = Field(default_factory=lambda: ThemeColors(light="#11171C", dark="#E8ECF0"))
    selection_color: ThemeColors = Field(
        default_factory=lambda: ThemeColors(light="#2272B4", dark="#8ACAFF")
    )
    visualization_colors: list[str] = Field(
        default_factory=lambda: [
            "#077A9D",
            "#FFAB00",
            "#00A972",
            "#FF3621",
            "#8BCAE7",
            "#AB4057",
            "#99DDB4",
            "#FCA4A1",
            "#919191",
            "#BF7080",
        ],
        description="Colors for charts and visualizations",
    )
    font_family: str = Field("Arial", description="Font family name")
    widget_header_alignment: Literal["LEFT", "CENTER", "RIGHT"] = Field("LEFT")


class GenieSettings(BaseModel):
    """Genie Space settings"""

    is_enabled: bool = Field(False, description="Whether Genie is enabled")
    enablement_mode: Literal["DISABLED", "ENABLED", "AUTO"] = Field("DISABLED")


class UISettings(BaseModel):
    """Complete UI settings for a dashboard"""

    theme: DashboardTheme = Field(default_factory=DashboardTheme)
    genie_space: GenieSettings = Field(default_factory=GenieSettings)
    apply_mode_enabled: bool = Field(False)


class DashboardState(BaseModel):
    """State of a created/loaded dashboard"""

    dashboard_id: str = Field(..., description="Unique dashboard ID")
    name: str = Field(..., description="Dashboard display name")
    embed_url: str | None = Field(None, description="Embed URL for iframe")
    dashboard_url: str | None = Field(None, description="Direct dashboard URL")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime | None = Field(None)
    ui_settings: UISettings | None = Field(None, description="Dashboard UI settings")
    genie_enabled: bool = Field(False, description="Whether Genie is enabled")
    user_id: str | None = Field(None, description="User who created/owns the dashboard")
    serialized_config: dict[str, Any] | None = Field(None, description="Full dashboard config JSON")


# =============================================================================
# User Preference Models
# =============================================================================


class UserPreference(BaseModel):
    """User preferences for the dashboard application"""

    user_id: str = Field(..., description="User identifier")
    default_theme: Literal["light", "dark", "system"] = Field("light")
    default_catalog: str | None = Field(None, description="Default Unity Catalog")
    default_schema: str | None = Field(None, description="Default schema")
    preferred_font_family: str = Field("Arial")
    sidebar_collapsed: bool = Field(False)
    recent_dashboards: list[str] = Field(default_factory=list, description="List of recent dashboard IDs")
    recent_tables: list[str] = Field(default_factory=list, description="List of recent table names")


# =============================================================================
# Conversation Models
# =============================================================================


class ConversationMessage(BaseModel):
    """A single message in a conversation"""

    id: str | None = Field(None, description="Unique message ID")
    role: ConversationRole = Field(..., description="Who sent the message")
    content: str = Field(..., description="Message content")
    reasoning: str | None = Field(None, description="Agent's reasoning (for agent messages)")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    context_type: ContextType = Field(ContextType.GENERATION, description="Type of operation")
    metadata: dict[str, Any] | None = Field(None, description="Additional metadata")


class ConversationSession(BaseModel):
    """A conversation session for dashboard operations"""

    session_id: str = Field(..., description="Unique session ID")
    user_id: str | None = Field(None, description="User ID")
    messages: list[ConversationMessage] = Field(default_factory=list)
    dashboard_id: str | None = Field(None, description="Associated dashboard ID")
    status: SessionStatus = Field(SessionStatus.PENDING)
    context_type: ContextType = Field(ContextType.GENERATION)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime | None = Field(None)
    proposed_config: dict[str, Any] | None = Field(None, description="Proposed dashboard configuration")
    session_metadata: dict[str, Any] | None = Field(None, description="Session metadata")


# =============================================================================
# Agent Response Models
# =============================================================================


class WidgetSuggestion(BaseModel):
    """A suggested widget from the agent"""

    widget_type: WidgetType = Field(..., description="Type of widget")
    title: str | None = Field(None, description="Widget title")
    reason: str | None = Field(None, description="Why this widget was chosen")
    config: dict[str, Any] = Field(default_factory=dict, description="Widget configuration")


class ContextTraceEntry(BaseModel):
    """Single entry in the context trace for conversational UI"""

    step: str = Field(..., description="Name of the step (e.g., fetch_columns, classify_intent)")
    source: Literal["system", "llm", "user"] = Field(..., description="Who generated this content")
    content: str = Field(..., description="The content/reasoning")
    timestamp: str = Field(..., description="ISO timestamp")


class AgentResponse(BaseModel):
    """Response from the AI agent"""

    reasoning: str = Field(..., description="Agent's reasoning and explanation")
    proposed_result: dict[str, Any] | None = Field(None, description="Proposed changes/configuration")
    requires_confirmation: bool = Field(True, description="Whether user confirmation is needed")
    widgets: list[WidgetSuggestion] = Field(default_factory=list, description="Suggested widgets")
    summary: str | None = Field(None, description="Brief summary of changes")
    session_id: str | None = Field(None, description="Session ID for this interaction")
    # LangGraph-specific fields
    intent: str | None = Field(None, description="Classified intent (add, remove, modify, improve)")
    audience: str | None = Field(None, description="Target audience for improve intent")
    context_trace: list[ContextTraceEntry] = Field(default_factory=list, description="Full context trace for conversational UI")
    proposed_changes: list[dict[str, Any]] = Field(default_factory=list, description="List of proposed widget changes")


# =============================================================================
# Infusion Models
# =============================================================================


class InfusionRequest(BaseModel):
    """Request to apply design infusion to a dashboard"""

    dashboard_id: str = Field(..., description="Dashboard to apply infusion to")
    mode: InfusionMode = Field(..., description="Infusion mode (image or prompt)")
    content: str = Field(..., description="Image base64 data or text prompt")
    filename: str | None = Field(None, description="Original filename for image uploads")


class DesignExtraction(BaseModel):
    """Extracted design elements from image or prompt"""

    canvas_background_color: str = Field("#FAFAFB")
    widget_background_color: str = Field("#FFFFFF")
    widget_border_color: str = Field("#E0E0E0")
    font_color: str = Field("#11171C")
    visualization_colors: list[str] = Field(default_factory=list)
    font_family: str = Field("Arial")


class InfusionResponse(BaseModel):
    """Response from design infusion operation"""

    session_id: str = Field(..., description="Session ID for confirm/refine flow")
    design: DesignExtraction = Field(..., description="Extracted design elements")
    reasoning: str = Field(..., description="AI reasoning for design choices")
    current_style_feedback: str | None = Field(None, description="Feedback on current dashboard style")
    summary: str | None = Field(None, description="Before → After comparison")
    ui_settings: dict[str, Any] = Field(..., description="Complete uiSettings JSON")
    requires_confirmation: bool = Field(True)


# =============================================================================
# Metrics Discovery Models
# =============================================================================


class WidgetCalculation(BaseModel):
    """Calculation details for a widget"""

    field_name: str = Field(..., description="Field/column name")
    expression: str | None = Field(None, description="SQL expression")
    aggregation: AggregationType | None = Field(None)


class WidgetDefinition(BaseModel):
    """Definition of a dashboard widget for metrics discovery"""

    title: str = Field(..., description="Widget title")
    widget_type: WidgetType = Field(..., description="Type of widget")
    page: str | None = Field(None, description="Page name")
    calculations: list[WidgetCalculation] = Field(default_factory=list)
    x_field: str | None = Field(None, description="X-axis field (for charts)")
    y_field: str | None = Field(None, description="Y-axis field (for charts)")
    value_field: str | None = Field(None, description="Value field (for counters)")
    color_field: str | None = Field(None, description="Color/grouping field")


class MetricInsight(BaseModel):
    """Business insight for a metric"""

    widget_title: str = Field(..., description="Widget this insight is about")
    metric_description: str = Field(..., description="What the metric measures")
    calculation_explanation: str = Field(..., description="How the metric is calculated")
    business_insight: str = Field(..., description="What users learn from this metric")


class MetricsDiscoveryResult(BaseModel):
    """Result of metrics discovery analysis"""

    dashboard_id: str = Field(..., description="Analyzed dashboard ID")
    widget_definitions: list[WidgetDefinition] = Field(default_factory=list)
    insights: list[MetricInsight] = Field(default_factory=list)
    total_widgets: int = Field(0)
    analysis_text: str | None = Field(None, description="Full analysis text from LLM")
    analyzed_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Request/Response Models for API
# =============================================================================


class GenerateDashboardRequest(BaseModel):
    """Request to generate a new dashboard"""

    prompt: str = Field(..., description="User's natural language request")
    table_name: str = Field(..., description="Full table name (catalog.schema.table)")
    session_id: str | None = Field(None, description="Existing session ID for refinement")
    infusion_data: dict[str, Any] | None = Field(None, description="Optional design infusion data")


class RefineRequest(BaseModel):
    """Request to refine a generation/infusion"""

    feedback: str = Field(..., description="User's refinement feedback")


class ConfirmRequest(BaseModel):
    """Request to confirm and apply changes"""

    apply: bool = Field(True, description="Whether to apply the changes")


class DashboardCreateResponse(BaseModel):
    """Response after creating a dashboard"""

    dashboard_id: str
    name: str
    embed_url: str
    dashboard_url: str
    genie_enabled: bool = False
    widgets_created: list[str] = Field(default_factory=list)
    reasoning: str | None = None


class PermissionCheckResponse(BaseModel):
    """Response from permission check"""

    has_permission: bool
    table_name: str
    error_message: str | None = None


class TableListResponse(BaseModel):
    """Response with list of tables"""

    tables: list[TableInfo]
    catalog: str
    schema_name: str = Field(..., alias="schema")

    class Config:
        populate_by_name = True
