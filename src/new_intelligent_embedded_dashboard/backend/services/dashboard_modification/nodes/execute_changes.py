"""
Execute Changes Node

Applies confirmed modifications to the dashboard configuration.
"""

import json
import random
import re
import string
from typing import Dict, Any, List

from ..schemas.state_schema import ModificationState
from ..state import add_to_context

# Import existing widget creation functions
from ...widgets import (
    create_counter_widget,
    create_bar_chart_widget,
    create_line_chart_widget,
    create_pie_chart_widget,
    create_table_widget,
    create_filter_widget,
    create_pivot_widget,
)


def _generate_column_name(
    title: str = None,
    expression: str = None,
    description: str = None,
) -> str:
    """
    Generate a clean column displayName from available inputs.
    
    Priority:
    1. Use title if available (converted to snake_case)
    2. Extract from expression (e.g., DATEDIFF(HOUR, a, b) -> "a_to_b_hours")
    3. Use description words
    4. Fallback to generic name
    
    Args:
        title: Widget title (e.g., "Average First Response Time")
        expression: SQL expression (e.g., "DATEDIFF(HOUR, created_time, first_response_time)")
        description: Column description
        
    Returns:
        Clean snake_case column name
    """
    def to_snake_case(text: str) -> str:
        """Convert text to snake_case."""
        # Remove special characters, keep alphanumeric and spaces
        text = re.sub(r'[^a-zA-Z0-9\s]', '', text)
        # Convert to lowercase and replace spaces with underscores
        text = re.sub(r'\s+', '_', text.strip().lower())
        # Remove consecutive underscores
        text = re.sub(r'_+', '_', text)
        return text.strip('_')
    
    # Try title first
    if title:
        name = to_snake_case(title)
        if name and len(name) >= 3:
            return name
    
    # Try to extract meaningful name from expression
    if expression:
        expr_upper = expression.upper()
        
        # Handle DATEDIFF/TIMEDIFF patterns
        match = re.search(r'(?:DATE|TIME)DIFF\s*\(\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*\)', expr_upper)
        if match:
            unit = match.group(1).lower()
            col1 = match.group(2).lower()
            col2 = match.group(3).lower()
            # Use the second column (usually the "to" column) with unit
            return f"{col2}_{unit}s"
        
        # Handle AVG/SUM/COUNT patterns
        match = re.search(r'(AVG|SUM|COUNT|MIN|MAX)\s*\(\s*(\w+)\s*\)', expr_upper)
        if match:
            agg = match.group(1).lower()
            col = match.group(2).lower()
            return f"{agg}_{col}"
        
        # Extract column names from expression
        cols = re.findall(r'\b([a-z_][a-z0-9_]*)\b', expression.lower())
        # Filter out SQL keywords
        sql_keywords = {'case', 'when', 'then', 'else', 'end', 'and', 'or', 'not', 
                       'null', 'coalesce', 'concat', 'hour', 'minute', 'day', 'month', 'year',
                       'datediff', 'timediff', 'avg', 'sum', 'count', 'min', 'max', 'floor', 'rand'}
        cols = [c for c in cols if c not in sql_keywords and len(c) > 2]
        if cols:
            return '_'.join(cols[:2]) + '_calc'
    
    # Try description
    if description:
        name = to_snake_case(description)
        # Take first few words
        parts = name.split('_')[:4]
        if parts:
            return '_'.join(parts)
    
    # Fallback
    return f"calculated_{random.randint(1000, 9999)}"


def _create_widget_from_proposal(
    proposal: Dict[str, Any],
    dataset_name: str,
) -> Dict[str, Any]:
    """
    Create a widget configuration from a proposal.
    """
    widget_type = proposal.get("widget_type", "").lower()
    config = proposal.get("config", {})
    
    if widget_type == "counter":
        return create_counter_widget(
            value_column=config.get("value_column", "id"),
            aggregation=config.get("aggregation", "COUNT"),
            dataset_name=dataset_name,
            title=config.get("title"),
        )
    
    elif widget_type == "bar_chart":
        return create_bar_chart_widget(
            x_column=config.get("x_column", "value"),
            y_column=config.get("y_column", "category"),
            y_aggregation=config.get("aggregation", "COUNT"),
            color_column=config.get("color_column"),
            dataset_name=dataset_name,
            title=config.get("title"),
        )
    
    elif widget_type == "line_chart":
        return create_line_chart_widget(
            x_column=config.get("x_column", "date"),
            y_column=config.get("y_column", "value"),
            y_aggregation=config.get("aggregation", "COUNT"),
            time_granularity=config.get("time_granularity", "MONTH"),
            color_column=config.get("color_column"),
            dataset_name=dataset_name,
            title=config.get("title"),
        )
    
    elif widget_type == "pie_chart":
        return create_pie_chart_widget(
            value_column=config.get("value_column", "value"),
            aggregation=config.get("aggregation", "COUNT"),
            category_column=config.get("category_column", "category"),
            dataset_name=dataset_name,
            title=config.get("title"),
        )
    
    elif widget_type == "table":
        columns = config.get("columns", [])
        return create_table_widget(
            title=config.get("title", "Data Table"),
            visible_columns=columns,
            dataset_name=dataset_name,
            all_columns=columns,
        )
    
    elif widget_type == "filter":
        return create_filter_widget(
            filter_column=config.get("column", "status"),
            dataset_name=dataset_name,
        )
    
    elif widget_type == "pivot":
        return create_pivot_widget(
            row_columns=config.get("row_columns", ["category"]),
            value_column=config.get("value_column", "value"),
            aggregation=config.get("aggregation", "SUM"),
            dataset_name=dataset_name,
            title=config.get("title"),
            column_columns=config.get("column_columns"),
        )
    
    # Unknown widget type - return None to signal preservation of original
    import logging
    logger = logging.getLogger(__name__)
    logger.warning(f"_create_widget_from_proposal: Unknown widget_type '{widget_type}', returning None to preserve original widget")
    return None


def _add_column_to_dataset(
    dashboard_config: Dict[str, Any],
    column: Dict[str, Any],
    dataset_name: str,
) -> None:
    """
    Add a calculated column to the dataset definition.
    
    Args:
        dashboard_config: Dashboard config to modify (in-place)
        column: Column definition with displayName, expression, description
        dataset_name: Name of the dataset to add the column to
    """
    import logging
    logger = logging.getLogger(__name__)
    
    datasets = dashboard_config.get("datasets", [])
    
    logger.info(f"_add_column_to_dataset: Looking for dataset '{dataset_name}'")
    logger.info(f"_add_column_to_dataset: Available datasets: {[d.get('name', d.get('displayName', 'unnamed')) for d in datasets]}")
    logger.info(f"_add_column_to_dataset: Column to add: {json.dumps(column, indent=2)}")
    
    matched_dataset = None
    
    for dataset in datasets:
        ds_name = dataset.get("name")
        ds_display_name = dataset.get("displayName")
        logger.info(f"_add_column_to_dataset: Checking dataset name='{ds_name}', displayName='{ds_display_name}'")
        
        # Match by name or displayName
        if ds_name == dataset_name or ds_display_name == dataset_name:
            matched_dataset = dataset
            logger.info(f"_add_column_to_dataset: MATCH FOUND!")
            break
    
    # Fallback: if no match, use the first dataset
    if not matched_dataset and datasets:
        matched_dataset = datasets[0]
        logger.warning(f"_add_column_to_dataset: No match found for '{dataset_name}', using first dataset: '{matched_dataset.get('name', matched_dataset.get('displayName', 'unnamed'))}'")
    
    if not matched_dataset:
        logger.error(f"_add_column_to_dataset: No datasets available in dashboard config!")
        return
    
    # Initialize columns list if not present
    if "columns" not in matched_dataset:
        matched_dataset["columns"] = []
        logger.info(f"_add_column_to_dataset: Initialized empty columns list")
    
    # Check if column already exists
    existing_names = {col.get("displayName", col.get("name", "")) for col in matched_dataset["columns"]}
    col_name = column.get("displayName", "calculated_column")
    
    logger.info(f"_add_column_to_dataset: Existing columns: {existing_names}")
    logger.info(f"_add_column_to_dataset: Adding column with name: '{col_name}'")
    
    if col_name not in existing_names:
        new_column = {
            "displayName": col_name,
            "expression": column.get("expression", ""),
            "description": column.get("description", ""),
        }
        matched_dataset["columns"].append(new_column)
        logger.info(f"_add_column_to_dataset: SUCCESS - Added column: {json.dumps(new_column, indent=2)}")
    else:
        logger.info(f"_add_column_to_dataset: Column '{col_name}' already exists, skipping")


def execute_changes_node(state: ModificationState) -> ModificationState:
    """
    Apply all confirmed modifications to the dashboard configuration.
    
    Args:
        state: Current graph state (with confirmed proposals)
        
    Returns:
        Updated state with dashboard_config modified
    """
    import logging
    logger = logging.getLogger(__name__)
    
    dashboard_config = json.loads(json.dumps(state.get("dashboard_config", {})))
    proposed_changes = state.get("proposed_changes", [])
    dataset_name = state.get("dataset_name", "default")
    
    logger.info(f"execute_changes_node: Processing {len(proposed_changes)} proposed changes")
    logger.info(f"execute_changes_node: dataset_name = '{dataset_name}'")
    
    # Log each proposal for debugging
    for i, proposal in enumerate(proposed_changes):
        logger.info(f"execute_changes_node: Proposal {i+1}: {json.dumps(proposal, indent=2)}")
        has_column = "column" in proposal or "calculated_column" in proposal
        logger.info(f"execute_changes_node: Proposal {i+1} has column object: {has_column}")
    
    # First, process any calculated columns from proposals
    # ALWAYS generate displayName from title/expression (ignore LLM's placeholder)
    # This ensures consistency between dataset column and widget value_column
    for proposal in proposed_changes:
        # Check both "column" and "calculated_column" keys (LLM may use either)
        column = proposal.get("column") or proposal.get("calculated_column")
        if column:
            logger.info(f"execute_changes_node: Found column object: {json.dumps(column, indent=2)}")
            # ALWAYS generate displayName from title/expression
            config = proposal.get("config", {})
            display_name = _generate_column_name(
                title=config.get("title"),
                expression=column.get("expression"),
                description=column.get("description"),
            )
            logger.info(f"Generated column displayName: {display_name}")
            
            # Set the displayName on the column
            column["displayName"] = display_name
            
            # Sync widget's value_column to use this calculated column
            if "config" not in proposal:
                proposal["config"] = {}
            proposal["config"]["value_column"] = display_name
            
            logger.info(f"Adding calculated column '{display_name}' and syncing with widget value_column")
            
            # Add to dataset
            _add_column_to_dataset(dashboard_config, column, dataset_name)
    
    # Get first page layout
    pages = dashboard_config.get("pages", [])
    if not pages:
        pages = [{"displayName": "Page 1", "layout": []}]
        dashboard_config["pages"] = pages
    
    page = pages[0]
    layout = page.get("layout", [])
    
    # Track changes
    widgets_added = []
    widgets_removed = []
    widgets_modified = []
    
    for proposal in proposed_changes:
        action = proposal.get("action")
        
        if action == "add":
            # Create widget
            widget = _create_widget_from_proposal(proposal, dataset_name)
            
            # Assign default position (will be adjusted by plan_layout)
            position = proposal.get("position", {
                "x": 0,
                "y": len(layout) * 4,  # Stack vertically for now
                "width": 3,
                "height": 4,
            })
            
            layout.append({
                "widget": widget,
                "position": position,
            })
            
            widgets_added.append({
                "name": widget.get("name"),
                "widget_type": proposal.get("widget_type"),
                "title": proposal.get("config", {}).get("title", ""),
            })
        
        elif action == "remove":
            widget_name = proposal.get("widget_name")
            
            # Find and remove
            for i, item in enumerate(layout):
                if item.get("widget", {}).get("name") == widget_name:
                    removed = layout.pop(i)
                    widgets_removed.append({
                        "name": widget_name,
                        "title": proposal.get("title", ""),
                    })
                    break
        
        elif action == "modify":
            widget_name = proposal.get("widget_name")
            proposal_config = proposal.get("config", {})
            proposal_position = proposal.get("position")
            widget_type = proposal.get("widget_type", "")
            
            # Determine if this is a position-only change
            # Position-only if:
            # 1. Position is specified AND
            # 2. Config is empty/minimal (no meaningful widget configuration changes)
            # We consider "meaningful" config changes as having value_column, x_column, y_column, aggregation, etc.
            meaningful_config_keys = {
                "value_column", "x_column", "y_column", "category_column", "color_column",
                "aggregation", "columns", "row_columns", "column_columns", "filter_column",
                "time_granularity", "expression"
            }
            has_meaningful_config = bool(
                proposal_config and 
                any(key in proposal_config for key in meaningful_config_keys)
            )
            
            is_position_only = (
                proposal_position is not None and 
                not has_meaningful_config
            )
            
            logger.info(f"execute_changes_node: Modify '{widget_name}' - position_only={is_position_only}, has_meaningful_config={has_meaningful_config}")
            logger.info(f"execute_changes_node: proposal_config keys: {list(proposal_config.keys()) if proposal_config else []}")
            
            # Find widget
            for i, item in enumerate(layout):
                if item.get("widget", {}).get("name") == widget_name:
                    original_widget = item.get("widget", {})
                    original_position = item.get("position", {})
                    
                    if is_position_only:
                        # Position-only change: keep original widget, only update position
                        logger.info(f"execute_changes_node: Position-only change for '{widget_name}'")
                        logger.info(f"execute_changes_node: Moving from {original_position} to {proposal_position}")
                        
                        layout[i] = {
                            "widget": original_widget,  # Keep original widget unchanged
                            "position": proposal_position,
                        }
                    else:
                        # Full modification: try to recreate widget with new config
                        logger.info(f"execute_changes_node: Full modification for '{widget_name}'")
                        
                        new_widget = _create_widget_from_proposal(proposal, dataset_name)
                        
                        # If widget creation failed (unknown type), preserve original widget
                        if new_widget is None:
                            logger.warning(f"execute_changes_node: Could not create widget for type '{widget_type}', preserving original")
                            new_widget = original_widget
                        else:
                            new_widget["name"] = widget_name  # Keep original name
                        
                        # Use specified position or keep original
                        position = proposal_position if proposal_position else original_position
                        
                        layout[i] = {
                            "widget": new_widget,
                            "position": position,
                        }
                    
                    widgets_modified.append({
                        "name": widget_name,
                        "widget_type": proposal.get("widget_type", original_widget.get("spec", {}).get("widgetType")),
                        "title": proposal_config.get("title", ""),
                        "position_changed": is_position_only,
                    })
                    break
    
    # Update page layout
    page["layout"] = layout
    
    # Build context message
    changes = []
    if widgets_added:
        changes.append(f"Added {len(widgets_added)} widget(s)")
    if widgets_removed:
        changes.append(f"Removed {len(widgets_removed)} widget(s)")
    if widgets_modified:
        changes.append(f"Modified {len(widgets_modified)} widget(s)")
    
    context_content = "Applied changes: " + (", ".join(changes) if changes else "No changes applied")
    state = add_to_context(state, "execute_changes", "system", context_content)
    
    return {
        **state,
        "dashboard_config": dashboard_config,
        "widgets_to_add": widgets_added,
        "widgets_to_remove": widgets_removed,
        "widgets_to_modify": widgets_modified,
    }
