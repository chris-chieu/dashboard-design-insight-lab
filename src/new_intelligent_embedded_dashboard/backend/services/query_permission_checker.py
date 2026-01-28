"""
Query Permission Checker Utility

This module tests SQL queries for permissions before displaying dashboards.
Instead of testing complex queries directly, it extracts table names and tests
simple SELECT queries on each table.
"""

import re
import json
from typing import List, Set, Tuple, Optional, Dict, Any
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState


def extract_table_names(sql_query: str) -> Set[str]:
    """
    Extract table names from a SQL query.
    
    Args:
        sql_query: SQL query string
    
    Returns:
        Set[str]: Set of fully qualified table names (without backticks)
    """
    # Remove comments
    sql_query = re.sub(r'--.*$', '', sql_query, flags=re.MULTILINE)
    sql_query = re.sub(r'/\*.*?\*/', '', sql_query, flags=re.DOTALL)
    
    # Pattern to match table names in FROM and JOIN clauses
    pattern = r'\b(?:FROM|JOIN)\s+(`?[a-zA-Z0-9_]+`?(?:\.`?[a-zA-Z0-9_]+`?){0,2})(?:\s+(?:AS\s+)?[a-zA-Z0-9_]+)?'
    
    tables = set()
    for match in re.finditer(pattern, sql_query, re.IGNORECASE):
        table_name = match.group(1)
        # Remove backticks from the table name
        table_name = table_name.replace('`', '')
        # Skip if it looks like a CTE or subquery alias
        if '.' in table_name or table_name.upper() not in ['VALUES', 'LATERAL', 'UNNEST']:
            tables.add(table_name)
    
    return tables


def test_dashboard_queries_for_permissions(
    dashboard_queries: List[Dict[str, str]],
    workspace_client: WorkspaceClient,
    warehouse_id: str
) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    Test all dashboard queries for permissions by extracting table names
    and testing simple SELECT queries on each table.
    
    Args:
        dashboard_queries: List of dict with 'name' and 'query' keys
        workspace_client: Databricks workspace client
        warehouse_id: Warehouse ID for SQL execution
    
    Returns:
        tuple: (success: bool, error_details: Optional[Dict])
            - If all tables are accessible: (True, None)
            - If any table fails: (False, error_details dict)
    """
    
    if not dashboard_queries:
        return True, None
    
    # Collect all unique tables from all queries
    all_tables = set()
    for query_info in dashboard_queries:
        sql_query = query_info['query']
        tables = extract_table_names(sql_query)
        all_tables.update(tables)
    
    # Filter out CTEs and dynamic tables
    tables_to_test = [t for t in all_tables if '.' in t and not t.upper().startswith('IDENTIFIER')]
    
    if not tables_to_test:
        return False, {
            "error_type": "unable_to_verify",
            "message": "Could not extract table names from dashboard queries for permission verification.",
            "details": f"Queries processed: {len(dashboard_queries)}"
        }
    
    # Test each table with a simple SELECT
    for idx, table_name in enumerate(sorted(tables_to_test), 1):
        # Check if this is a metric view
        is_metric_view = False
        test_query = f"SELECT * FROM {table_name} LIMIT 1"
        
        try:
            table_info = workspace_client.tables.get(full_name=table_name)
            
            # Check for measure columns
            has_measure_columns = False
            if table_info.columns:
                for col in table_info.columns:
                    if hasattr(col, 'type_json') and col.type_json:
                        try:
                            type_data = json.loads(col.type_json) if isinstance(col.type_json, str) else col.type_json
                            metadata = type_data.get('metadata', {})
                            metric_view_type = metadata.get('metric_view.type', '')
                            
                            if metric_view_type == 'measure':
                                has_measure_columns = True
                                break
                        except Exception:
                            pass
            
            is_metric_view = has_measure_columns
            
            if is_metric_view:
                # Build a simple test query for metric view
                first_dimension = None
                first_measure = None
                
                for col in table_info.columns:
                    is_measure = False
                    if hasattr(col, 'type_json') and col.type_json:
                        try:
                            type_data = json.loads(col.type_json) if isinstance(col.type_json, str) else col.type_json
                            metadata = type_data.get('metadata', {})
                            metric_view_type = metadata.get('metric_view.type', '')
                            is_measure = (metric_view_type == 'measure')
                        except Exception:
                            pass
                    
                    if is_measure and not first_measure:
                        first_measure = col.name
                    elif not is_measure and not first_dimension:
                        first_dimension = col.name
                    
                    if first_measure and first_dimension:
                        break
                
                if first_measure and first_dimension:
                    test_query = f"SELECT {first_dimension}, MEASURE({first_measure}) FROM {table_name} GROUP BY {first_dimension} LIMIT 1"
                elif first_measure:
                    test_query = f"SELECT MEASURE({first_measure}) FROM {table_name} LIMIT 1"
                    
        except Exception:
            # Fall back to SELECT *
            pass
        
        try:
            response = workspace_client.statement_execution.execute_statement(
                warehouse_id=warehouse_id,
                statement=test_query,
                wait_timeout='30s'
            )
            
            if response.status and response.status.state == StatementState.FAILED:
                error_msg = str(response.status.error) if response.status.error else "Unknown error"
                
                if 'INSUFFICIENT_PERMISSIONS' in error_msg or 'does not have' in error_msg.lower() or 'ServiceError' in error_msg:
                    return False, {
                        "error_type": "insufficient_permissions",
                        "table": table_name,
                        "message": "You don't have permissions to access the required tables.",
                        "details": error_msg
                    }
                else:
                    return False, {
                        "error_type": "table_access_error",
                        "table": table_name,
                        "message": f"Cannot access table: {table_name}",
                        "details": error_msg
                    }
        
        except Exception as test_error:
            error_msg = str(test_error)
            
            if 'INSUFFICIENT_PERMISSIONS' in error_msg or 'does not have' in error_msg.lower() or 'ServiceError' in error_msg:
                return False, {
                    "error_type": "insufficient_permissions",
                    "table": table_name,
                    "message": "You don't have permissions to access the required tables.",
                    "details": error_msg
                }
            else:
                return False, {
                    "error_type": "table_access_error",
                    "table": table_name,
                    "message": f"An error occurred while testing access to: {table_name}",
                    "details": error_msg
                }
    
    return True, None


def check_table_permission(
    workspace_client: WorkspaceClient,
    warehouse_id: str,
    full_table_name: str
) -> Tuple[bool, Optional[str]]:
    """
    Check if the current user has permission to access a specific table.
    
    Args:
        workspace_client: Databricks workspace client
        warehouse_id: Warehouse ID for SQL execution
        full_table_name: Full table name (catalog.schema.table)
        
    Returns:
        tuple: (has_permission: bool, error_message: Optional[str])
    """
    try:
        test_query = f"SELECT * FROM {full_table_name} LIMIT 1"
        
        response = workspace_client.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=test_query,
            wait_timeout='30s'
        )
        
        if response.status and response.status.state == StatementState.FAILED:
            error_msg = str(response.status.error) if response.status.error else "Access denied"
            return False, error_msg
        
        return True, None
        
    except Exception as e:
        return False, str(e)
