"""
Table Inspector Module

Provides utilities to inspect Unity Catalog tables and extract their metadata.
"""

import json
import random
import string
from typing import List, Dict, Tuple, Any, Optional
from databricks.sdk import WorkspaceClient


def list_tables_from_schema(
    workspace_client: WorkspaceClient,
    catalog: str,
    schema: str
) -> List[Dict[str, str]]:
    """
    List all tables from a specific Unity Catalog schema
    
    Args:
        workspace_client: Databricks workspace client
        catalog: Catalog name (e.g., 'christophe_chieu')
        schema: Schema name (e.g., 'certified_tables')
        
    Returns:
        List of dictionaries with table information
    """
    try:
        tables = []
        # List all tables in the schema
        for table in workspace_client.tables.list(catalog_name=catalog, schema_name=schema):
            full_name = f"{table.catalog_name}.{table.schema_name}.{table.name}"
            
            # Map table type to friendly name
            if table.table_type is None or str(table.table_type).upper() == 'NONE':
                type_display = "Metrics View"
            elif 'MANAGED' in str(table.table_type).upper():
                type_display = "Table"
            elif 'EXTERNAL' in str(table.table_type).upper():
                type_display = "External Table"
            elif 'VIEW' in str(table.table_type).upper():
                type_display = "View"
            else:
                type_display = str(table.table_type)
            
            tables.append({
                'label': f"{table.name} ({type_display})",
                'value': full_name,
                'name': table.name,
                'type': type_display
            })
        
        return sorted(tables, key=lambda x: x['label'])
    
    except Exception as e:
        print(f"Error listing tables from {catalog}.{schema}: {e}")
        return []


def get_table_columns(
    workspace_client: WorkspaceClient,
    full_table_name: str
) -> Tuple[List[Dict[str, Any]], str, str, bool]:
    """
    Get column information for a Unity Catalog table
    
    Args:
        workspace_client: Databricks workspace client
        full_table_name: Full table name in format 'catalog.schema.table'
        
    Returns:
        Tuple of (list of column info dicts, SQL query string, table comment, is_metric_view)
    """
    try:
        # Parse the full table name
        parts = full_table_name.split('.')
        if len(parts) != 3:
            return [], "", "", False
        
        catalog, schema, table = parts
        
        # Get table information
        table_info = workspace_client.tables.get(full_name=full_table_name)
        
        # Extract table comment
        table_comment = table_info.comment if hasattr(table_info, 'comment') and table_info.comment else "No description available"
        
        # Check if this is a metric view by looking for measure columns
        is_metric_view = False
        columns = []
        if table_info.columns:
            for col in table_info.columns:
                # Convert to string to ensure JSON serializable (type_name can be ColumnTypeName enum)
                col_type = str(col.type_name) if hasattr(col, 'type_name') and col.type_name else col.type_text
                
                # Check type_json metadata for metric_view.type
                is_measure = False
                if hasattr(col, 'type_json') and col.type_json:
                    try:
                        type_data = json.loads(col.type_json) if isinstance(col.type_json, str) else col.type_json
                        metadata = type_data.get('metadata', {})
                        metric_view_type = metadata.get('metric_view.type', '')
                        
                        if metric_view_type == 'measure':
                            is_measure = True
                            is_metric_view = True
                    except Exception:
                        pass
                
                columns.append({
                    'name': col.name,
                    'type': col_type if col_type and col_type != "NONE" else "MEASURE" if is_measure else "STRING",
                    'comment': col.comment if hasattr(col, 'comment') and col.comment else "No description available",
                    'is_measure': is_measure
                })
        
        # Create SQL query
        sql_query = f"SELECT * FROM {full_table_name}"
        
        return columns, sql_query, table_comment, is_metric_view
    
    except Exception as e:
        print(f"Error getting columns from {full_table_name}: {e}")
        return [], "", "", False


def create_dataset_from_table(
    workspace_client: WorkspaceClient,
    full_table_name: str
) -> Optional[Dict[str, Any]]:
    """
    Create a dataset configuration from a Unity Catalog table
    
    Args:
        workspace_client: Databricks workspace client
        full_table_name: Full table name in format 'catalog.schema.table'
        
    Returns:
        Dataset configuration dictionary matching Databricks dashboard format
    """
    try:
        columns_info, sql_query, table_comment, is_metric_view = get_table_columns(workspace_client, full_table_name)
        
        if not columns_info:
            return None
        
        # Generate a unique 8-character alphanumeric name for the dataset
        dataset_id = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
        
        # Format table name with backticks
        parts = full_table_name.split('.')
        if len(parts) == 3:
            formatted_table = f"`{parts[0]}`.`{parts[1]}`.`{parts[2]}`"
        else:
            formatted_table = full_table_name
        
        # For metric views, use asset_name instead of queryLines
        if is_metric_view:
            dataset = {
                'name': dataset_id,
                'displayName': full_table_name.split('.')[-1],
                'asset_name': full_table_name
            }
        else:
            # Regular table - use SELECT * with queryLines
            query_lines = [
                "SELECT\n",
                "  *\n",
                "FROM\n",
                f"  {formatted_table}\n"
            ]
            
            dataset = {
                'name': dataset_id,
                'displayName': full_table_name.split('.')[-1],
                'queryLines': query_lines
            }
        
        return dataset
    
    except Exception as e:
        print(f"Error creating dataset from {full_table_name}: {e}")
        return None


def get_table_info(
    workspace_client: WorkspaceClient,
    full_table_name: str
) -> Dict[str, Any]:
    """
    Get comprehensive table information including columns, comment, and type.
    
    Args:
        workspace_client: Databricks workspace client
        full_table_name: Full table name in format 'catalog.schema.table'
        
    Returns:
        Dictionary with table information
    """
    columns, sql_query, table_comment, is_metric_view = get_table_columns(workspace_client, full_table_name)
    
    return {
        "full_name": full_table_name,
        "table_name": full_table_name.split('.')[-1] if '.' in full_table_name else full_table_name,
        "comment": table_comment,
        "is_metric_view": is_metric_view,
        "columns": columns,
        "column_names": [col['name'] for col in columns],
        "column_count": len(columns)
    }
