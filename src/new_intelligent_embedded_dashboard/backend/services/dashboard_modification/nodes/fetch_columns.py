"""
Fetch Columns Node

Entry point node that loads column metadata from the dashboard configuration.
"""

from typing import Dict, Any

from ..schemas.state_schema import ModificationState
from ..state import add_to_context, extract_widgets_from_config, extract_datasets_from_config, get_dataset_name_from_config


def fetch_columns_node(state: ModificationState) -> ModificationState:
    """
    Fetch columns from the dashboard's dataset.
    
    This is always the first node in the graph - it ensures we have
    column metadata before any other operations.
    
    Args:
        state: Current graph state
        
    Returns:
        Updated state with columns_metadata populated
    """
    dashboard_config = state.get("dashboard_config", {})
    
    # Extract datasets
    datasets = extract_datasets_from_config(dashboard_config)
    dataset_name = get_dataset_name_from_config(dashboard_config)
    
    # Extract columns from dataset
    # For now, we rely on columns_metadata being passed in via initial state
    # (from the table_inspector service at the router level)
    columns = state.get("columns_metadata", [])
    
    # If columns not provided, try to extract from dataset configuration
    if not columns and datasets:
        dataset = datasets[0]
        # Check if dataset has column definitions
        if "columns" in dataset:
            columns = [
                {
                    "name": col.get("displayName", col.get("name", "")),
                    "type": col.get("type", "STRING"),
                    "is_measure": False,
                    "comment": col.get("description", ""),
                }
                for col in dataset.get("columns", [])
            ]
    
    # Extract existing widgets
    existing_widgets = extract_widgets_from_config(dashboard_config)
    
    # Build context summary
    measure_count = sum(1 for c in columns if c.get("is_measure", False))
    dimension_count = len(columns) - measure_count
    widget_count = len([w for w in existing_widgets if not w.get("is_spacer")])
    
    # Include column names for debugging (limit to first 30 for readability)
    column_names = [c.get("name", "unknown") for c in columns]
    column_list_str = ", ".join(column_names[:30])
    if len(column_names) > 30:
        column_list_str += f"... (+{len(column_names) - 30} more)"
    
    context_content = (
        f"Found {len(columns)} columns ({measure_count} measures, {dimension_count} dimensions) "
        f"and {widget_count} existing widgets in dashboard."
    )
    
    if columns:
        context_content += f" Available columns: {column_list_str}"
    else:
        context_content += " WARNING: No columns available - column validation will be limited."
    
    # Add to context trace
    state = add_to_context(state, "fetch_columns", "system", context_content)
    
    return {
        **state,
        "columns_metadata": columns,
        "existing_widgets": existing_widgets,
        "dataset_name": dataset_name,
    }
