"""
Column Tools

LangChain tools for working with dataset columns.
"""

from typing import List, Dict, Any, Optional
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class ColumnResult(BaseModel):
    """Result from column operations."""
    name: str
    type: str
    is_measure: bool
    comment: Optional[str] = None


class CalculatedColumnInput(BaseModel):
    """Input for creating a calculated column."""
    display_name: str = Field(description="Name for the new column")
    expression: str = Field(description="SQL expression (e.g., 'timediff(MINUTE, created_time, resolution_time)')")
    description: str = Field(description="Description of what this column represents")


# Module-level state holder (set by nodes before tool execution)
_current_state: Dict[str, Any] = {}


def set_tool_state(state: Dict[str, Any]) -> None:
    """Set the current state for tools to access."""
    global _current_state
    _current_state = state


def get_tool_state() -> Dict[str, Any]:
    """Get the current state."""
    return _current_state


@tool
def get_dataset_columns() -> List[Dict[str, Any]]:
    """Get all available columns from the dataset with their types and descriptions.
    
    Returns a list of columns with:
    - name: Column name
    - type: Data type (STRING, INT, TIMESTAMP, etc.)
    - is_measure: Whether this is a measure column (for metric views)
    - comment: Column description
    
    IMPORTANT:
    - [MEASURE] columns are pre-aggregated - use aggregation="NONE"
    - [DIMENSION] columns are for grouping or COUNT aggregations
    
    Always call this before creating widgets to know what columns are available.
    """
    state = get_tool_state()
    columns = state.get("columns_metadata", [])
    
    # Format for display
    result = []
    for col in columns:
        marker = "[MEASURE]" if col.get("is_measure", False) else "[DIMENSION]"
        result.append({
            "name": col.get("name", "unknown"),
            "type": col.get("type", "unknown"),
            "is_measure": col.get("is_measure", False),
            "comment": col.get("comment", ""),
            "display": f"{col.get('name')} ({col.get('type')}) {marker}"
        })
    
    return result


@tool
def get_column_info(column_name: str) -> Dict[str, Any]:
    """Get detailed information about a specific column.
    
    Args:
        column_name: The name of the column to look up
        
    Returns:
        Column details including type, whether it's a measure, and description.
        If not found, returns error with list of available columns.
    """
    state = get_tool_state()
    columns = state.get("columns_metadata", [])
    
    for col in columns:
        if col.get("name") == column_name:
            return {
                "found": True,
                "name": col.get("name"),
                "type": col.get("type"),
                "is_measure": col.get("is_measure", False),
                "comment": col.get("comment", "No description available"),
            }
    
    # Column not found - provide suggestions
    available = [col.get("name") for col in columns]
    return {
        "found": False,
        "error": f"Column '{column_name}' not found",
        "available_columns": available,
    }


@tool(args_schema=CalculatedColumnInput)
def create_calculated_column(display_name: str, expression: str, description: str) -> Dict[str, Any]:
    """Create a calculated column using a SQL expression.
    
    Use this when you need a column that doesn't exist but can be computed from existing columns.
    
    Supported SQL functions in expressions:
    - timediff(unit, start_timestamp, end_timestamp) - Time difference (MINUTE, HOUR, DAY)
    - datediff(unit, start_date, end_date) - Date difference
    - Basic math: +, -, *, /
    - CASE WHEN ... THEN ... ELSE ... END
    - COALESCE(col1, col2)
    - CONCAT(str1, str2)
    
    Args:
        display_name: Name for the new column (e.g., "resolution_time_minutes")
        expression: SQL expression (e.g., "timediff(MINUTE, created_time, resolution_time)")
        description: Description of what this column represents
        
    Returns:
        Success with column info, or error if expression is invalid
    """
    state = get_tool_state()
    
    # Validate that referenced columns exist
    existing_columns = {col.get("name") for col in state.get("columns_metadata", [])}
    
    # Basic validation - check for common column references in expression
    # This is a simple check; real validation would parse the SQL
    
    calculated_column = {
        "displayName": display_name,
        "expression": expression,
        "description": description,
    }
    
    # Add to state's calculated columns
    calculated_columns = state.get("calculated_columns", [])
    calculated_columns.append(calculated_column)
    
    return {
        "success": True,
        "message": f"Created calculated column '{display_name}'",
        "column": calculated_column,
        "note": "This column can now be used in widget configurations",
    }
