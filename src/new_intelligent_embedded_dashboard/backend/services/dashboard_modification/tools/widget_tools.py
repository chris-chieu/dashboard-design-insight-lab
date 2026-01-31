"""
Widget Tools

LangChain tools for working with dashboard widgets.
"""

from typing import List, Dict, Any, Optional, Literal
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from ..schemas.widget_schemas import (
    CounterConfig,
    BarChartConfig,
    LineChartConfig,
    PieChartConfig,
    TableConfig,
    FilterConfig,
    PivotConfig,
)
from .column_tools import get_tool_state


# =============================================================================
# Widget Query Tools
# =============================================================================

@tool
def list_dashboard_widgets() -> List[Dict[str, Any]]:
    """List all widgets currently on the dashboard.
    
    Returns a list of widgets with:
    - widget_name: Internal ID (use this for remove/modify operations)
    - widget_type: Type of widget (counter, bar_chart, etc.)
    - title: Display title
    - position: Grid position {x, y, width, height}
    - columns_used: List of columns used by this widget
    
    Use widget_name (not title) for reliable identification in remove/modify operations.
    """
    state = get_tool_state()
    existing_widgets = state.get("existing_widgets", [])
    
    result = []
    for w in existing_widgets:
        if w.get("is_spacer"):
            continue
            
        # Extract columns used
        columns_used = []
        encodings = w.get("encodings", {})
        if "x" in encodings:
            columns_used.append(encodings["x"].get("fieldName", ""))
        if "y" in encodings:
            columns_used.append(encodings["y"].get("fieldName", ""))
        if "value" in encodings:
            columns_used.append(encodings["value"].get("fieldName", ""))
        for field in w.get("fields", []):
            if isinstance(field, dict) and "name" in field:
                columns_used.append(field["name"])
        
        result.append({
            "widget_name": w.get("widget_name", ""),
            "widget_type": w.get("widget_type", "unknown"),
            "title": w.get("title", "(no title)"),
            "position": w.get("position", {}),
            "columns_used": [c for c in columns_used if c],
        })
    
    return result


@tool
def find_widget(search_term: str) -> List[Dict[str, Any]]:
    """Find widgets by title, type, or column name.
    
    Args:
        search_term: Text to search for (case-insensitive)
        
    Returns:
        List of matching widgets with their details
    """
    state = get_tool_state()
    existing_widgets = state.get("existing_widgets", [])
    search_lower = search_term.lower()
    
    matches = []
    for w in existing_widgets:
        if w.get("is_spacer"):
            continue
            
        # Check title
        title = w.get("title", "").lower()
        widget_type = w.get("widget_type", "").lower()
        widget_name = w.get("widget_name", "").lower()
        
        # Check columns
        columns_str = str(w.get("encodings", {})).lower() + str(w.get("fields", [])).lower()
        
        if (search_lower in title or 
            search_lower in widget_type or 
            search_lower in widget_name or
            search_lower in columns_str):
            matches.append({
                "widget_name": w.get("widget_name", ""),
                "widget_type": w.get("widget_type", "unknown"),
                "title": w.get("title", "(no title)"),
                "position": w.get("position", {}),
            })
    
    if not matches:
        return [{"message": f"No widgets found matching '{search_term}'"}]
    
    return matches


# =============================================================================
# Widget Creation Tools
# =============================================================================

@tool(args_schema=CounterConfig)
def add_counter(value_column: str, aggregation: str, title: Optional[str] = None) -> Dict[str, Any]:
    """Add a counter widget showing a single aggregated value.
    
    Best for: KPIs, totals, counts, averages.
    Great for: Leadership dashboards, quick metrics.
    
    Args:
        value_column: Column to aggregate
        aggregation: COUNT, SUM, AVG, MAX, MIN, or NONE (for metric view measures)
        title: Display title (optional)
    """
    proposal = {
        "action": "add",
        "widget_type": "counter",
        "config": {
            "value_column": value_column,
            "aggregation": aggregation,
            "title": title,
        },
        "reason": f"Adding counter for {value_column} with {aggregation} aggregation",
    }
    
    return {"success": True, "proposal": proposal}


@tool(args_schema=BarChartConfig)
def add_bar_chart(
    x_column: str,
    y_column: str,
    aggregation: str = "COUNT",
    color_column: Optional[str] = None,
    title: Optional[str] = None,
) -> Dict[str, Any]:
    """Add a horizontal bar chart widget.
    
    Best for: Comparing categories, showing rankings.
    
    Args:
        x_column: Column for bar length (the measure)
        y_column: Column for categories (bars)
        aggregation: COUNT, SUM, AVG, MAX, MIN, or NONE (for measures)
        color_column: Optional column for color grouping
        title: Chart title
    """
    proposal = {
        "action": "add",
        "widget_type": "bar_chart",
        "config": {
            "x_column": x_column,
            "y_column": y_column,
            "aggregation": aggregation,
            "color_column": color_column,
            "title": title,
        },
        "reason": f"Adding bar chart: {y_column} by {x_column}",
    }
    
    return {"success": True, "proposal": proposal}


@tool(args_schema=LineChartConfig)
def add_line_chart(
    x_column: str,
    y_column: str,
    aggregation: str = "COUNT",
    time_granularity: str = "MONTH",
    color_column: Optional[str] = None,
    title: Optional[str] = None,
) -> Dict[str, Any]:
    """Add a line chart widget for trends over time.
    
    Best for: Time series, trends, changes over time.
    
    Args:
        x_column: Column for x-axis (usually date/timestamp)
        y_column: Column for y-axis values
        aggregation: COUNT, SUM, AVG, MAX, MIN, or NONE (for measures)
        time_granularity: YEAR, QUARTER, MONTH, WEEK, DAY, or HOUR
        color_column: Optional column for multiple lines
        title: Chart title
    """
    proposal = {
        "action": "add",
        "widget_type": "line_chart",
        "config": {
            "x_column": x_column,
            "y_column": y_column,
            "aggregation": aggregation,
            "time_granularity": time_granularity,
            "color_column": color_column,
            "title": title,
        },
        "reason": f"Adding line chart: {y_column} over {x_column} ({time_granularity})",
    }
    
    return {"success": True, "proposal": proposal}


@tool(args_schema=PieChartConfig)
def add_pie_chart(
    value_column: str,
    category_column: str,
    aggregation: str = "COUNT",
    title: Optional[str] = None,
) -> Dict[str, Any]:
    """Add a pie chart widget showing distribution.
    
    Best for: Showing proportions, category distribution.
    
    Args:
        value_column: Column for slice sizes
        category_column: Column for slice labels
        aggregation: COUNT, SUM, AVG, MAX, MIN, or NONE (for measures)
        title: Chart title
    """
    proposal = {
        "action": "add",
        "widget_type": "pie_chart",
        "config": {
            "value_column": value_column,
            "category_column": category_column,
            "aggregation": aggregation,
            "title": title,
        },
        "reason": f"Adding pie chart: {value_column} by {category_column}",
    }
    
    return {"success": True, "proposal": proposal}


@tool(args_schema=TableConfig)
def add_table(columns: List[str], title: Optional[str] = None) -> Dict[str, Any]:
    """Add a table widget showing detailed data.
    
    Best for: Detailed data, drill-down views, analyst dashboards.
    
    Args:
        columns: List of column names to display
        title: Table title
    """
    proposal = {
        "action": "add",
        "widget_type": "table",
        "config": {
            "columns": columns,
            "title": title,
        },
        "reason": f"Adding table with columns: {', '.join(columns[:3])}{'...' if len(columns) > 3 else ''}",
    }
    
    return {"success": True, "proposal": proposal}


@tool(args_schema=FilterConfig)
def add_filter(column: str) -> Dict[str, Any]:
    """Add a filter widget for interactive filtering.
    
    Args:
        column: Column to filter on
    """
    proposal = {
        "action": "add",
        "widget_type": "filter",
        "config": {
            "column": column,
        },
        "reason": f"Adding filter for {column}",
    }
    
    return {"success": True, "proposal": proposal}


@tool(args_schema=PivotConfig)
def add_pivot(
    row_columns: List[str],
    value_column: str,
    aggregation: str = "SUM",
    column_columns: Optional[List[str]] = None,
    title: Optional[str] = None,
) -> Dict[str, Any]:
    """Add a pivot table widget for cross-dimensional analysis.
    
    Best for: Analyst dashboards, detailed breakdowns.
    
    Args:
        row_columns: Columns for row grouping
        value_column: Column for values
        aggregation: COUNT, SUM, AVG, MAX, MIN, or NONE (for measures)
        column_columns: Optional columns for column grouping
        title: Pivot title
    """
    proposal = {
        "action": "add",
        "widget_type": "pivot",
        "config": {
            "row_columns": row_columns,
            "value_column": value_column,
            "aggregation": aggregation,
            "column_columns": column_columns,
            "title": title,
        },
        "reason": f"Adding pivot: {value_column} by {', '.join(row_columns)}",
    }
    
    return {"success": True, "proposal": proposal}


# =============================================================================
# Widget Modification Tools
# =============================================================================

@tool
def remove_widget(widget_name: str) -> Dict[str, Any]:
    """Remove a widget from the dashboard.
    
    Args:
        widget_name: The widget's internal name (from list_dashboard_widgets)
        
    Use widget_name, not title, for reliable identification.
    """
    state = get_tool_state()
    existing_widgets = state.get("existing_widgets", [])
    
    # Verify widget exists
    found = False
    widget_info = None
    for w in existing_widgets:
        if w.get("widget_name") == widget_name:
            found = True
            widget_info = w
            break
    
    if not found:
        available = [w.get("widget_name") for w in existing_widgets if not w.get("is_spacer")]
        return {
            "success": False,
            "error": f"Widget '{widget_name}' not found",
            "available_widgets": available,
        }
    
    proposal = {
        "action": "remove",
        "widget_name": widget_name,
        "widget_type": widget_info.get("widget_type"),
        "title": widget_info.get("title", ""),
        "reason": f"Removing widget: {widget_info.get('title', widget_name)}",
    }
    
    return {"success": True, "proposal": proposal}


@tool
def modify_widget(
    widget_name: str,
    widget_type: str,
    new_config: Dict[str, Any],
) -> Dict[str, Any]:
    """Modify an existing widget's configuration.
    
    Args:
        widget_name: The widget's internal name (from list_dashboard_widgets)
        widget_type: New widget type (can be same or different)
        new_config: New configuration matching the widget type
    """
    state = get_tool_state()
    existing_widgets = state.get("existing_widgets", [])
    
    # Verify widget exists
    found = False
    widget_info = None
    for w in existing_widgets:
        if w.get("widget_name") == widget_name:
            found = True
            widget_info = w
            break
    
    if not found:
        available = [w.get("widget_name") for w in existing_widgets if not w.get("is_spacer")]
        return {
            "success": False,
            "error": f"Widget '{widget_name}' not found",
            "available_widgets": available,
        }
    
    proposal = {
        "action": "modify",
        "widget_name": widget_name,
        "widget_type": widget_type,
        "config": new_config,
        "position": widget_info.get("position"),
        "reason": f"Modifying widget: {widget_info.get('title', widget_name)} to {widget_type}",
    }
    
    return {"success": True, "proposal": proposal}


# =============================================================================
# Analysis Tools
# =============================================================================

AUDIENCE_GUIDANCE = {
    "leadership": {
        "focus": ["counters", "line_chart", "pie_chart"],
        "avoid": ["detailed tables", "complex pivots"],
        "description": "High-level KPIs and trends",
    },
    "analysts": {
        "focus": ["table", "pivot", "filter", "bar_chart"],
        "avoid": [],
        "description": "Detailed data with interactive exploration",
    },
    "operations": {
        "focus": ["pie_chart", "bar_chart", "table", "filter"],
        "avoid": ["complex aggregations"],
        "description": "Status breakdowns and actionable items",
    },
    "general": {
        "focus": ["counter", "line_chart", "bar_chart", "filter"],
        "avoid": [],
        "description": "Balanced mix of KPIs and visualizations",
    },
}


@tool
def analyse_current_widgets(audience: str = "general") -> Dict[str, Any]:
    """Analyze current dashboard and suggest improvements based on audience.
    
    Call this when user makes a vague request like:
    - "Improve my dashboard"
    - "Add more metrics for my CFO meeting"
    - "What am I missing?"
    - "Complete my dashboard for leadership"
    
    Args:
        audience: Target audience - "leadership", "analysts", "operations", or "general"
                  Extract from user prompt (e.g., "CFO meeting" -> "leadership")
    
    Returns suggestions for user review. Do NOT auto-apply.
    """
    state = get_tool_state()
    columns = state.get("columns_metadata", [])
    existing_widgets = state.get("existing_widgets", [])
    
    # Get columns currently visualized
    visualized_columns = set()
    for w in existing_widgets:
        if w.get("is_spacer"):
            continue
        encodings = w.get("encodings", {})
        if "x" in encodings:
            visualized_columns.add(encodings["x"].get("fieldName", ""))
        if "y" in encodings:
            visualized_columns.add(encodings["y"].get("fieldName", ""))
        if "value" in encodings:
            visualized_columns.add(encodings["value"].get("fieldName", ""))
    
    # Find unused columns
    all_column_names = {col.get("name") for col in columns}
    unused_columns = all_column_names - visualized_columns
    
    # Get audience guidance
    guidance = AUDIENCE_GUIDANCE.get(audience, AUDIENCE_GUIDANCE["general"])
    
    # Categorize unused columns
    measure_columns = [col for col in columns if col.get("is_measure") and col.get("name") in unused_columns]
    dimension_columns = [col for col in columns if not col.get("is_measure") and col.get("name") in unused_columns]
    timestamp_columns = [col for col in columns if "timestamp" in col.get("type", "").lower() or "date" in col.get("type", "").lower()]
    
    # Generate suggestions based on audience
    suggestions = []
    
    # Counters for measures (especially for leadership)
    if "counters" in guidance["focus"] or "counter" in guidance["focus"]:
        for col in measure_columns[:2]:
            suggestions.append({
                "widget_type": "counter",
                "config": {
                    "value_column": col["name"],
                    "aggregation": "NONE",
                    "title": f"Total {col['name'].replace('_', ' ').title()}",
                },
                "reason": f"KPI counter for measure: {col['name']}",
            })
    
    # Line chart for trends
    if "line_chart" in guidance["focus"] and timestamp_columns and measure_columns:
        ts_col = timestamp_columns[0]
        m_col = measure_columns[0] if measure_columns else None
        if m_col:
            suggestions.append({
                "widget_type": "line_chart",
                "config": {
                    "x_column": ts_col["name"],
                    "y_column": m_col["name"],
                    "aggregation": "NONE",
                    "time_granularity": "MONTH",
                    "title": f"{m_col['name'].replace('_', ' ').title()} Trend",
                },
                "reason": f"Time trend for {m_col['name']}",
            })
    
    # Bar/Pie chart for distribution
    if dimension_columns and ("bar_chart" in guidance["focus"] or "pie_chart" in guidance["focus"]):
        dim_col = dimension_columns[0]
        widget_type = "pie_chart" if "pie_chart" in guidance["focus"] else "bar_chart"
        suggestions.append({
            "widget_type": widget_type,
            "config": {
                "category_column" if widget_type == "pie_chart" else "y_column": dim_col["name"],
                "value_column" if widget_type == "pie_chart" else "x_column": dim_col["name"],
                "aggregation": "COUNT",
                "title": f"Distribution by {dim_col['name'].replace('_', ' ').title()}",
            },
            "reason": f"Distribution breakdown by {dim_col['name']}",
        })
    
    # Table for detailed data (analysts)
    if "table" in guidance["focus"] and dimension_columns:
        table_cols = [col["name"] for col in dimension_columns[:5]]
        suggestions.append({
            "widget_type": "table",
            "config": {
                "columns": table_cols,
                "title": "Data Details",
            },
            "reason": "Detailed data table for drill-down",
        })
    
    # Filter for interactivity
    if "filter" in guidance["focus"] and dimension_columns:
        filter_col = dimension_columns[0]
        suggestions.append({
            "widget_type": "filter",
            "config": {
                "column": filter_col["name"],
            },
            "reason": f"Interactive filter for {filter_col['name']}",
        })
    
    return {
        "current_widget_count": len([w for w in existing_widgets if not w.get("is_spacer")]),
        "columns_not_visualized": list(unused_columns),
        "audience": audience,
        "audience_description": guidance["description"],
        "suggested_widgets": suggestions[:5],  # Limit to 5 suggestions
        "note": "These are suggestions for user review. They will not be applied until confirmed.",
    }
