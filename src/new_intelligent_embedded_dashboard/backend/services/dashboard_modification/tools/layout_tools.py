"""
Layout Tools

LangChain tools for planning widget layout.
"""

from typing import Dict, Any, List
from langchain_core.tools import tool

from .column_tools import get_tool_state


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


@tool
def plan_layout() -> Dict[str, Any]:
    """Plan optimal positions for all widgets on the dashboard grid.
    
    Call this after all add/remove/modify operations are complete.
    
    Assigns positions following visual hierarchy:
    1. Filters at top
    2. Counters below filters
    3. Charts in middle
    4. Tables at bottom
    
    Returns layout plan with positions for each widget.
    """
    state = get_tool_state()
    
    # Gather all widgets that will be on the final dashboard
    existing_widgets = state.get("existing_widgets", [])
    widgets_to_add = state.get("widgets_to_add", [])
    widgets_to_remove = state.get("widgets_to_remove", [])
    widgets_to_modify = state.get("widgets_to_modify", [])
    
    # Get widget names to remove
    remove_names = {w.get("widget_name") for w in widgets_to_remove}
    modify_names = {w.get("widget_name") for w in widgets_to_modify}
    
    # Start with existing widgets (excluding removed ones)
    final_widgets = []
    for w in existing_widgets:
        if w.get("is_spacer"):
            continue
        if w.get("widget_name") in remove_names:
            continue
        if w.get("widget_name") in modify_names:
            # Find the modification
            for mod in widgets_to_modify:
                if mod.get("widget_name") == w.get("widget_name"):
                    final_widgets.append({
                        "widget_name": w.get("widget_name"),
                        "widget_type": mod.get("widget_type", w.get("widget_type")),
                        "title": mod.get("config", {}).get("title", w.get("title")),
                    })
                    break
        else:
            final_widgets.append({
                "widget_name": w.get("widget_name"),
                "widget_type": w.get("widget_type"),
                "title": w.get("title"),
            })
    
    # Add new widgets
    for w in widgets_to_add:
        final_widgets.append({
            "widget_name": w.get("name", f"new_widget_{len(final_widgets)}"),
            "widget_type": w.get("widget_type", "unknown"),
            "title": w.get("config", {}).get("title", ""),
        })
    
    # Sort by priority
    final_widgets.sort(key=lambda w: WIDGET_PRIORITY.get(w.get("widget_type", "text"), 10))
    
    # Assign positions
    layout = []
    current_y = 0
    current_x = 0
    row_height = 0
    
    for widget in final_widgets:
        widget_type = widget.get("widget_type", "text")
        size = WIDGET_SIZES.get(widget_type, {"width": 2, "height": 2})
        width = size["width"]
        height = size["height"]
        
        # Check if widget fits in current row
        if current_x + width > GRID_WIDTH:
            # Move to next row
            current_y += row_height
            current_x = 0
            row_height = 0
        
        layout.append({
            "widget_name": widget.get("widget_name"),
            "widget_type": widget_type,
            "title": widget.get("title"),
            "position": {
                "x": current_x,
                "y": current_y,
                "width": width,
                "height": height,
            },
        })
        
        current_x += width
        row_height = max(row_height, height)
    
    return {
        "success": True,
        "total_widgets": len(layout),
        "layout": layout,
        "note": "Layout follows visual hierarchy: filters -> counters -> charts -> tables",
    }
