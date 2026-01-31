"""
Widget Schemas

Pydantic models for widget configurations and modification results.
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Literal, Dict, Any


# =============================================================================
# Widget Configuration Schemas
# =============================================================================

class CounterConfig(BaseModel):
    """Configuration for a counter widget."""
    value_column: str = Field(description="Column to aggregate")
    aggregation: Literal["COUNT", "SUM", "AVG", "MAX", "MIN", "NONE"] = Field(
        description="Aggregation type. Use NONE for metric view measures."
    )
    title: Optional[str] = Field(default=None, description="Display title")


class BarChartConfig(BaseModel):
    """Configuration for a bar chart widget."""
    x_column: str = Field(description="Column for the measure (horizontal bars)")
    y_column: str = Field(description="Column for categories (vertical axis)")
    aggregation: Literal["COUNT", "SUM", "AVG", "MAX", "MIN", "NONE"] = Field(
        default="COUNT",
        description="Aggregation for x_column. Use NONE for metric view measures."
    )
    color_column: Optional[str] = Field(default=None, description="Optional column for color grouping")
    title: Optional[str] = Field(default=None, description="Chart title")


class LineChartConfig(BaseModel):
    """Configuration for a line chart widget."""
    x_column: str = Field(description="Column for x-axis (usually date/time)")
    y_column: str = Field(description="Column for y-axis values")
    aggregation: Literal["COUNT", "SUM", "AVG", "MAX", "MIN", "NONE"] = Field(
        default="COUNT",
        description="Aggregation for y_column. Use NONE for metric view measures."
    )
    time_granularity: Literal["YEAR", "QUARTER", "MONTH", "WEEK", "DAY", "HOUR"] = Field(
        default="MONTH",
        description="Time granularity for x-axis"
    )
    color_column: Optional[str] = Field(default=None, description="Optional column for multiple lines")
    title: Optional[str] = Field(default=None, description="Chart title")


class PieChartConfig(BaseModel):
    """Configuration for a pie chart widget."""
    value_column: str = Field(description="Column for slice values")
    aggregation: Literal["COUNT", "SUM", "AVG", "MAX", "MIN", "NONE"] = Field(
        default="COUNT",
        description="Aggregation for value_column. Use NONE for metric view measures."
    )
    category_column: str = Field(description="Column for slice categories")
    title: Optional[str] = Field(default=None, description="Chart title")


class TableConfig(BaseModel):
    """Configuration for a table widget."""
    columns: List[str] = Field(description="List of columns to display")
    title: Optional[str] = Field(default=None, description="Table title")


class FilterConfig(BaseModel):
    """Configuration for a filter widget."""
    column: str = Field(description="Column to filter on")


class PivotConfig(BaseModel):
    """Configuration for a pivot table widget."""
    row_columns: List[str] = Field(description="Columns for row grouping")
    value_column: str = Field(description="Column for values")
    aggregation: Literal["COUNT", "SUM", "AVG", "MAX", "MIN", "NONE"] = Field(
        default="SUM",
        description="Aggregation for value_column. Use NONE for metric view measures."
    )
    column_columns: Optional[List[str]] = Field(default=None, description="Optional columns for column grouping")
    title: Optional[str] = Field(default=None, description="Pivot title")


# =============================================================================
# Proposal and Result Schemas
# =============================================================================

class WidgetProposal(BaseModel):
    """A proposed widget change."""
    action: Literal["add", "remove", "modify"] = Field(description="Type of action")
    widget_type: Optional[str] = Field(default=None, description="Widget type for add/modify")
    widget_name: Optional[str] = Field(default=None, description="Widget name for remove/modify")
    config: Optional[Dict[str, Any]] = Field(default=None, description="Widget configuration")
    position: Optional[Dict[str, int]] = Field(default=None, description="Grid position")
    reason: str = Field(description="Explanation for this change")


class ModificationResult(BaseModel):
    """Result of a widget modification operation."""
    success: bool = Field(description="Whether the operation succeeded")
    message: str = Field(description="Human-readable result message")
    widget_id: Optional[str] = Field(default=None, description="ID of created/modified widget")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    suggestions: Optional[List[str]] = Field(default=None, description="Suggestions for fixing errors")


class CalculatedColumnConfig(BaseModel):
    """Configuration for a calculated column."""
    display_name: str = Field(description="Name for the new column")
    expression: str = Field(description="SQL expression")
    description: str = Field(description="Description of what this column represents")


class ColumnInfo(BaseModel):
    """Information about a dataset column."""
    name: str = Field(description="Column name")
    type: str = Field(description="Data type")
    is_measure: bool = Field(default=False, description="Whether this is a measure column")
    comment: Optional[str] = Field(default=None, description="Column description")


class WidgetInfo(BaseModel):
    """Information about an existing widget."""
    widget_name: str = Field(description="Internal widget ID")
    widget_type: str = Field(description="Type of widget")
    title: str = Field(description="Display title")
    position: Dict[str, int] = Field(description="Grid position")
    columns_used: List[str] = Field(default_factory=list, description="Columns used by this widget")
