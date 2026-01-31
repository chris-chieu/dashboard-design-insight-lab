"""
Propose Improve Node

Analyzes current dashboard and suggests improvements based on audience.
"""

from typing import Dict, Any, List

from ..schemas.state_schema import ModificationState
from ..state import add_to_context
from ..validators.column_validator import ColumnValidator


AUDIENCE_GUIDANCE = {
    "leadership": {
        "focus": ["counter", "line_chart", "pie_chart"],
        "avoid": ["table", "pivot"],
        "description": "High-level KPIs, trends, and summary distributions",
    },
    "analysts": {
        "focus": ["table", "pivot", "filter", "bar_chart"],
        "avoid": [],
        "description": "Detailed data with interactive exploration capabilities",
    },
    "operations": {
        "focus": ["pie_chart", "bar_chart", "table", "filter"],
        "avoid": ["complex aggregations"],
        "description": "Status breakdowns and actionable item lists",
    },
    "general": {
        "focus": ["counter", "line_chart", "bar_chart", "filter"],
        "avoid": [],
        "description": "Balanced mix of KPIs and visualizations",
    },
}


def _get_visualized_columns(existing_widgets: List[Dict[str, Any]]) -> set:
    """Get set of columns currently visualized."""
    visualized = set()
    
    for w in existing_widgets:
        if w.get("is_spacer"):
            continue
        
        encodings = w.get("encodings", {})
        for key in ["x", "y", "value", "color"]:
            if key in encodings:
                field = encodings[key].get("fieldName")
                if field:
                    visualized.add(field)
        
        # Check rows/columns for pivots
        for key in ["rows", "columns"]:
            if key in encodings:
                for item in encodings.get(key, []):
                    if isinstance(item, dict) and "fieldName" in item:
                        visualized.add(item["fieldName"])
    
    return visualized


def _suggest_widgets_for_audience(
    audience: str,
    columns: List[Dict[str, Any]],
    existing_widgets: List[Dict[str, Any]],
    validator: ColumnValidator,
) -> List[Dict[str, Any]]:
    """Generate widget suggestions based on audience."""
    guidance = AUDIENCE_GUIDANCE.get(audience, AUDIENCE_GUIDANCE["general"])
    focus_types = guidance["focus"]
    
    visualized = _get_visualized_columns(existing_widgets)
    existing_types = {w.get("widget_type") for w in existing_widgets if not w.get("is_spacer")}
    
    measures = validator.get_measure_columns()
    dimensions = validator.get_dimension_columns()
    timestamps = validator.get_timestamp_columns()
    
    suggestions = []
    
    # Counter suggestions for measures
    if "counter" in focus_types:
        unvisualized_measures = [m for m in measures if m not in visualized]
        for measure in unvisualized_measures[:2]:
            col_info = validator.get_column_info(measure)
            suggestions.append({
                "action": "add",
                "widget_type": "counter",
                "config": {
                    "value_column": measure,
                    "aggregation": "NONE",
                    "title": f"Total {measure.replace('_', ' ').title()}",
                },
                "reason": f"KPI counter for key measure: {measure}",
            })
    
    # Line chart for trends
    if "line_chart" in focus_types and timestamps and not any(w.get("widget_type") == "line_chart" for w in existing_widgets):
        ts_col = timestamps[0]
        value_col = measures[0] if measures else (dimensions[0] if dimensions else None)
        
        if value_col and ts_col not in visualized:
            is_measure = value_col in measures
            suggestions.append({
                "action": "add",
                "widget_type": "line_chart",
                "config": {
                    "x_column": ts_col,
                    "y_column": value_col,
                    "aggregation": "NONE" if is_measure else "COUNT",
                    "time_granularity": "MONTH",
                    "title": f"{value_col.replace('_', ' ').title()} Trend",
                },
                "reason": f"Time trend visualization for {value_col}",
            })
    
    # Pie chart for distribution
    if "pie_chart" in focus_types and dimensions:
        unvisualized_dims = [d for d in dimensions if d not in visualized]
        if unvisualized_dims and "pie_chart" not in existing_types:
            dim = unvisualized_dims[0]
            suggestions.append({
                "action": "add",
                "widget_type": "pie_chart",
                "config": {
                    "value_column": dim,
                    "category_column": dim,
                    "aggregation": "COUNT",
                    "title": f"Distribution by {dim.replace('_', ' ').title()}",
                },
                "reason": f"Category distribution breakdown for {dim}",
            })
    
    # Bar chart for comparison
    if "bar_chart" in focus_types and dimensions:
        unvisualized_dims = [d for d in dimensions if d not in visualized]
        if unvisualized_dims and "bar_chart" not in existing_types:
            dim = unvisualized_dims[0] if unvisualized_dims else dimensions[0]
            value = measures[0] if measures else dim
            is_measure = value in measures
            suggestions.append({
                "action": "add",
                "widget_type": "bar_chart",
                "config": {
                    "x_column": value,
                    "y_column": dim,
                    "aggregation": "NONE" if is_measure else "COUNT",
                    "title": f"{dim.replace('_', ' ').title()} Comparison",
                },
                "reason": f"Comparison chart for {dim}",
            })
    
    # Table for detailed data
    if "table" in focus_types and "table" not in existing_types:
        table_cols = dimensions[:5] if dimensions else [c["name"] for c in columns[:5]]
        suggestions.append({
            "action": "add",
            "widget_type": "table",
            "config": {
                "columns": table_cols,
                "title": "Data Details",
            },
            "reason": "Detailed data table for drill-down analysis",
        })
    
    # Filter for interactivity
    if "filter" in focus_types and "filter" not in existing_types and dimensions:
        filter_col = dimensions[0]
        suggestions.append({
            "action": "add",
            "widget_type": "filter",
            "config": {
                "column": filter_col,
            },
            "reason": f"Interactive filter for {filter_col}",
        })
    
    return suggestions[:5]  # Limit to 5 suggestions


def propose_improve_node(state: ModificationState) -> ModificationState:
    """
    Analyze dashboard and propose improvements for target audience.
    
    Args:
        state: Current graph state
        
    Returns:
        Updated state with proposed_changes and awaiting_confirmation
    """
    columns = state.get("columns_metadata", [])
    existing_widgets = state.get("existing_widgets", [])
    audience = state.get("audience", "general")
    
    validator = ColumnValidator(columns)
    
    # Generate suggestions
    suggestions = _suggest_widgets_for_audience(
        audience=audience,
        columns=columns,
        existing_widgets=existing_widgets,
        validator=validator,
    )
    
    guidance = AUDIENCE_GUIDANCE.get(audience, AUDIENCE_GUIDANCE["general"])
    
    if not suggestions:
        reasoning = f"Dashboard appears complete for {audience} audience. No additional widgets suggested."
    else:
        widget_types = [s.get("widget_type") for s in suggestions]
        reasoning = (
            f"Suggesting {len(suggestions)} widgets for {audience} audience: "
            f"{', '.join(widget_types)}. {guidance['description']}."
        )
    
    state = add_to_context(state, "propose_improve", "llm", reasoning)
    
    return {
        **state,
        "proposed_changes": suggestions,
        "reasoning": reasoning,
        "awaiting_confirmation": True,
    }
