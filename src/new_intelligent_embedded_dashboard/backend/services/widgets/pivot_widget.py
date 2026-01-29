"""
Pivot Widget Generator
Creates pivot table widget configurations for Databricks Lakeview dashboards

Supports:
- Row dimensions (rows in the pivot table)
- Column dimensions (columns in the pivot table)
- Measure columns with MEASURE() for metric views
- Regular aggregations (SUM, COUNT, AVG, etc.) for standard tables
"""
from typing import List, Optional


def create_pivot_widget(
    row_columns: List[str],
    value_column: str,
    aggregation: str = "SUM",
    dataset_name: str = "39a5402c",
    widget_name: Optional[str] = None,
    title: Optional[str] = None,
    column_columns: Optional[List[str]] = None,
) -> dict:
    """
    Create a pivot table widget configuration for Databricks Lakeview
    
    Args:
        row_columns: List of columns to use as row dimensions
        value_column: Column to aggregate in cells
        aggregation: Aggregation function (SUM, COUNT, AVG, MAX, MIN, NONE)
                     Use "NONE" for metric view measures (uses MEASURE() function)
        dataset_name: Dataset identifier
        widget_name: Optional custom widget name
        title: Optional title for the pivot table
        column_columns: Optional list of columns to use as column dimensions
        
    Returns:
        Pivot widget configuration dictionary
    
    Example for metric view:
        create_pivot_widget(
            row_columns=["facility_name"],
            column_columns=["acuity_level"],
            value_column="elderly_ed_visits",
            aggregation="NONE",  # Uses MEASURE() for metric views
            dataset_name="xqf0eyfu",
            title="Facility Performance Summary"
        )
    """
    # Default column_columns to empty list
    if column_columns is None:
        column_columns = []
    
    # Generate widget name
    if widget_name is None:
        all_dims = row_columns + column_columns
        widget_name = f"pivot_{'_'.join(all_dims[:2])}".lower()
        # Databricks enforces max 63 characters for widget names
        if len(widget_name) > 63:
            widget_name = widget_name[:63]
    
    # Generate user-friendly default title if not provided
    if not title:
        # Convert aggregation to readable format
        agg_display = {
            'count': 'Count',
            'sum': 'Total',
            'avg': 'Average',
            'max': 'Maximum',
            'min': 'Minimum',
            'none': ''  # For metric views, no prefix needed
        }.get(aggregation.lower(), aggregation.title())
        
        # Convert column names to readable format
        value_display = value_column.replace('_', ' ').title()
        row_display = ', '.join([col.replace('_', ' ').title() for col in row_columns])
        
        if column_columns:
            col_display = ', '.join([col.replace('_', ' ').title() for col in column_columns])
            if agg_display:
                title = f"{agg_display} {value_display} by {row_display} and {col_display}"
            else:
                title = f"{value_display} by {row_display} and {col_display}"
        else:
            if agg_display:
                title = f"{agg_display} {value_display} by {row_display}"
            else:
                title = f"{value_display} by {row_display}"
    
    # Build aggregation expression
    # For metric views, "NONE" means use MEASURE() directly
    agg_upper = aggregation.upper()
    if agg_upper == "NONE":
        agg_field_name = f"measure({value_column})"
        agg_expression = f"MEASURE(`{value_column}`)"
    elif agg_upper == "COUNT":
        agg_field_name = f"count({value_column})"
        agg_expression = f"COUNT(`{value_column}`)"
    elif agg_upper == "SUM":
        agg_field_name = f"sum({value_column})"
        agg_expression = f"SUM(`{value_column}`)"
    elif agg_upper == "AVG":
        agg_field_name = f"avg({value_column})"
        agg_expression = f"AVG(`{value_column}`)"
    elif agg_upper == "MAX":
        agg_field_name = f"max({value_column})"
        agg_expression = f"MAX(`{value_column}`)"
    elif agg_upper == "MIN":
        agg_field_name = f"min({value_column})"
        agg_expression = f"MIN(`{value_column}`)"
    else:
        agg_field_name = f"sum({value_column})"
        agg_expression = f"SUM(`{value_column}`)"
    
    # Build query fields - row columns, then column columns, then aggregated value
    query_fields = []
    
    # Add row dimension columns
    for row_col in row_columns:
        query_fields.append({
            "name": row_col,
            "expression": f"`{row_col}`"
        })
    
    # Add column dimension columns
    for col_col in column_columns:
        query_fields.append({
            "name": col_col,
            "expression": f"`{col_col}`"
        })
    
    # Add the measure/aggregation field
    query_fields.append({
        "name": agg_field_name,
        "expression": agg_expression
    })
    
    # Build cube grouping sets - separate set for each dimension
    grouping_sets = []
    
    # Add grouping set for row columns
    if row_columns:
        grouping_sets.append({"fieldNames": list(row_columns)})
    
    # Add grouping set for column columns
    if column_columns:
        grouping_sets.append({"fieldNames": list(column_columns)})
    
    # If no grouping sets, add empty one
    if not grouping_sets:
        grouping_sets.append({})
    
    # Build orders - sort by all dimension columns
    orders = []
    
    # Order by row columns
    for row_col in row_columns:
        orders.append({
            "direction": "ASC",
            "expression": f"`{row_col}`"
        })
    
    # Order by column columns
    for col_col in column_columns:
        orders.append({
            "direction": "ASC",
            "expression": f"`{col_col}`"
        })
    
    # Build row encodings
    row_encodings = []
    for row_col in row_columns:
        row_encodings.append({
            "fieldName": row_col
        })
    
    # Build column encodings
    column_encodings = []
    for col_col in column_columns:
        column_encodings.append({
            "fieldName": col_col
        })
    
    # Build encodings object
    encodings = {
        "rows": row_encodings,
        "cell": {
            "type": "multi-cell",
            "fields": [
                {
                    "fieldName": agg_field_name,
                    "cellType": "text"
                }
            ]
        }
    }
    
    # Add column encodings if there are column dimensions
    if column_encodings:
        encodings["columns"] = column_encodings
    
    widget_config = {
        "name": widget_name,
        "queries": [
            {
                "name": "main_query",
                "query": {
                    "datasetName": dataset_name,
                    "fields": query_fields,
                    "cubeGroupingSets": {
                        "sets": grouping_sets
                    },
                    "disaggregated": False,
                    "orders": orders
                }
            }
        ],
        "spec": {
            "version": 3,
            "widgetType": "pivot",
            "encodings": encodings,
            "frame": {
                "title": title,
                "showTitle": True
            }
        }
    }
    
    return widget_config
