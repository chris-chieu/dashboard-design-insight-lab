"""
Plan Layout Node

Arranges widgets in an optimal layout following visual hierarchy.
"""

import json
from typing import Dict, Any, List

from ..schemas.state_schema import ModificationState
from ..state import add_to_context


# Widget type priority for visual hierarchy (lower = higher on page)
WIDGET_PRIORITY = {
    "filter": 1,
    "counter": 2,
    "line_chart": 3,
    "bar_chart": 4,
    "pie_chart": 5,
    "pivot": 6,
    "table": 7,
    "text": 8,
}

# Default widget sizes
WIDGET_SIZES = {
    "filter": {"width": 2, "height": 1},
    "counter": {"width": 2, "height": 2},
    "line_chart": {"width": 3, "height": 4},
    "bar_chart": {"width": 3, "height": 4},
    "pie_chart": {"width": 2, "height": 4},
    "pivot": {"width": 3, "height": 4},
    "table": {"width": 6, "height": 4},
    "text": {"width": 6, "height": 1},
}

GRID_WIDTH = 6


def _get_widget_type(widget: Dict[str, Any]) -> str:
    """Extract widget type from widget configuration."""
    spec = widget.get("spec", {})
    widget_type = spec.get("widgetType", "").lower()
    
    # Check for text widget
    if "multilineTextboxSpec" in widget:
        return "text"
    
    # Map API types to our types
    type_mapping = {
        "counter": "counter",
        "bar": "bar_chart",
        "line": "line_chart",
        "pie": "pie_chart",
        "table": "table",
        "pivot": "pivot",
        "filter": "filter",
    }
    
    for key, value in type_mapping.items():
        if key in widget_type:
            return value
    
    return "unknown"


def plan_layout_node(state: ModificationState) -> ModificationState:
    """
    Plan optimal layout for all widgets on the dashboard.
    
    Follows visual hierarchy:
    1. Filters at top
    2. Counters below filters
    3. Charts in middle
    4. Tables at bottom
    
    IMPORTANT: If user explicitly requested position changes, those are respected
    and auto-layout is skipped for those widgets.
    
    Args:
        state: Current graph state
        
    Returns:
        Updated state with layout_plan and updated dashboard_config
    """
    dashboard_config = json.loads(json.dumps(state.get("dashboard_config", {})))
    proposed_changes = state.get("proposed_changes", [])
    
    # Check if any proposed changes include explicit position changes
    # If so, we should respect user-specified positions
    user_position_changes = {}
    for proposal in proposed_changes:
        if proposal.get("position"):
            widget_name = proposal.get("widget_name", "")
            user_position_changes[widget_name] = proposal["position"]
    
    # If user explicitly specified positions, skip auto-layout entirely
    # to respect their choices
    if user_position_changes:
        context_content = (
            f"Preserved user-specified positions for {len(user_position_changes)} widget(s). "
            f"Skipping auto-layout to respect user's positioning choices."
        )
        state = add_to_context(state, "plan_layout", "system", context_content)
        return {
            **state,
            "layout_plan": {
                "user_positions_preserved": list(user_position_changes.keys()),
            },
        }
    
    pages = dashboard_config.get("pages", [])
    if not pages:
        state = add_to_context(state, "plan_layout", "system", "No pages in dashboard")
        return {**state, "layout_plan": None}
    
    page = pages[0]
    layout = page.get("layout", [])
    
    # Extract widget info for sorting
    widgets_info = []
    for item in layout:
        widget = item.get("widget", {})
        widget_type = _get_widget_type(widget)
        
        # Skip spacers
        if widget_type == "text":
            spec = widget.get("multilineTextboxSpec", {})
            lines = spec.get("lines", [])
            if not lines or (len(lines) == 1 and not lines[0].strip()):
                continue
        
        widgets_info.append({
            "widget": widget,
            "widget_type": widget_type,
            "original_position": item.get("position", {}),
            "priority": WIDGET_PRIORITY.get(widget_type, 10),
        })
    
    # Sort by priority
    widgets_info.sort(key=lambda w: w["priority"])
    
    # Assign positions
    new_layout = []
    current_y = 0
    current_x = 0
    row_height = 0
    
    layout_summary = []
    
    for info in widgets_info:
        widget_type = info["widget_type"]
        size = WIDGET_SIZES.get(widget_type, {"width": 2, "height": 2})
        width = size["width"]
        height = size["height"]
        
        # Check if widget fits in current row
        if current_x + width > GRID_WIDTH:
            # Move to next row
            current_y += row_height
            current_x = 0
            row_height = 0
        
        new_position = {
            "x": current_x,
            "y": current_y,
            "width": width,
            "height": height,
        }
        
        new_layout.append({
            "widget": info["widget"],
            "position": new_position,
        })
        
        layout_summary.append({
            "widget_name": info["widget"].get("name"),
            "widget_type": widget_type,
            "position": new_position,
        })
        
        current_x += width
        row_height = max(row_height, height)
    
    # Update page layout
    page["layout"] = new_layout
    
    # Build context message
    context_content = (
        f"Optimized layout for {len(new_layout)} widgets. "
        f"Visual hierarchy: filters -> counters -> charts -> tables."
    )
    state = add_to_context(state, "plan_layout", "system", context_content)
    
    return {
        **state,
        "dashboard_config": dashboard_config,
        "layout_plan": {
            "total_widgets": len(new_layout),
            "layout": layout_summary,
        },
    }
