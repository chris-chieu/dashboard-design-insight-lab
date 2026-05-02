"""
Column metadata extraction utilities.

Extracts column metadata from dashboard datasets using:
1. Query execution (LIMIT 0) to capture JOINs, aliases, calculated fields
2. Unity Catalog metadata enrichment for comments and is_measure flags
"""

import logging
import re

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

from ..config import conf
from .table_inspector import get_table_columns

logger = logging.getLogger(__name__)


def extract_table_name_from_sql(query: str) -> str | None:
    """
    Extract table name from SQL query using multiple patterns.
    Handles various SQL formatting styles.
    """
    normalized_query = " ".join(query.split())

    # Standard format with backticks: FROM `catalog`.`schema`.`table`
    pattern1 = r'FROM\s+`([^`]+)`\s*\.\s*`([^`]+)`\s*\.\s*`([^`]+)`'
    match = re.search(pattern1, normalized_query, re.IGNORECASE)
    if match:
        return f"{match.group(1)}.{match.group(2)}.{match.group(3)}"

    # Mixed format: FROM `catalog`.`schema`.table or catalog.schema.`table`
    pattern2 = r'FROM\s+`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?'
    match = re.search(pattern2, normalized_query, re.IGNORECASE)
    if match:
        return f"{match.group(1)}.{match.group(2)}.{match.group(3)}"

    # Two-part name (schema.table) — can't determine full path
    pattern3 = r'FROM\s+`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?(?:\s|$|WHERE|ORDER|GROUP|LIMIT)'
    match = re.search(pattern3, normalized_query, re.IGNORECASE)
    if match:
        return None

    return None


def get_columns_from_query_execution(
    obo_ws: WorkspaceClient,
    sql_query: str,
    warehouse_id: str,
) -> list:
    """
    Execute a query with LIMIT 0 to get the actual result schema.
    Captures all columns including JOINed tables, aliases, and calculated fields.
    """
    try:
        clean_query = sql_query.strip().rstrip(";").strip()
        schema_query = f"SELECT * FROM ({clean_query}) AS _schema_query LIMIT 0"

        response = obo_ws.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=schema_query,
            wait_timeout="30s",
        )

        if response.status and response.status.state == StatementState.FAILED:
            error_msg = str(response.status.error) if response.status.error else "Unknown error"
            logger.warning(f"Query execution failed for schema extraction: {error_msg}")
            return []

        columns = []
        if response.manifest and response.manifest.schema and response.manifest.schema.columns:
            for col in response.manifest.schema.columns:
                columns.append({
                    "name": col.name,
                    "type": str(col.type_name) if col.type_name else "STRING",
                    "comment": "",
                    "is_measure": False,
                })
            logger.debug(f"Extracted {len(columns)} columns from query execution")

        return columns

    except Exception as e:
        logger.warning(f"Failed to get columns from query execution: {str(e)}")
        return []


def extract_all_table_names_from_sql(sql_query: str) -> list:
    """
    Extract ALL table names from a SQL query (including JOINs).
    Returns fully qualified table names (catalog.schema.table).
    """
    sql_query = re.sub(r"--.*$", "", sql_query, flags=re.MULTILINE)
    sql_query = re.sub(r"/\*.*?\*/", "", sql_query, flags=re.DOTALL)
    normalized_query = " ".join(sql_query.split())

    tables = []
    pattern = r'(?:FROM|JOIN)\s+`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?\s*\.\s*`?([a-zA-Z0-9_]+)`?'
    for match in re.finditer(pattern, normalized_query, re.IGNORECASE):
        table_name = f"{match.group(1)}.{match.group(2)}.{match.group(3)}"
        if table_name not in tables:
            tables.append(table_name)

    return tables


def extract_columns_metadata(
    obo_ws: WorkspaceClient,
    serialized: dict,
    warehouse_id: str = None,
) -> list:
    """
    Extract column metadata from dashboard datasets.

    Uses a hybrid approach:
    1. Execute dataset query with LIMIT 0 to get actual result columns
    2. Enrich with Unity Catalog metadata (comments, is_measure) where available
    """
    wh_id = warehouse_id or conf.databricks.warehouse_id
    if not wh_id:
        logger.warning("No warehouse_id available - falling back to UC-only column extraction")
        return extract_columns_metadata_legacy(obo_ws, serialized)

    columns_metadata = []
    datasets = serialized.get("datasets", [])
    logger.info(f"Extracting columns from {len(datasets)} dataset(s) using query execution")

    for dataset in datasets:
        dataset_name = dataset.get("displayName", dataset.get("name", "unknown"))
        sql_query = None

        if "asset_name" in dataset:
            asset_name = dataset["asset_name"]
            sql_query = f"SELECT * FROM {asset_name}"
            logger.debug(f"Dataset '{dataset_name}': Using asset_name = {asset_name}")
        elif "queryLines" in dataset:
            sql_query = "".join(dataset.get("queryLines", []))
            logger.debug(f"Dataset '{dataset_name}': Using queryLines")
        elif "query" in dataset:
            sql_query = dataset.get("query", "")
            logger.debug(f"Dataset '{dataset_name}': Using query field")
        else:
            logger.warning(f"Dataset '{dataset_name}': No asset_name, queryLines, or query field found")
            continue

        if not sql_query or not sql_query.strip():
            logger.warning(f"Dataset '{dataset_name}': Empty SQL query")
            continue

        query_columns = get_columns_from_query_execution(obo_ws, sql_query, wh_id)

        if not query_columns:
            logger.warning(f"Dataset '{dataset_name}': Query execution failed, falling back to UC extraction")
            table_name = extract_table_name_from_sql(sql_query) if "asset_name" not in dataset else dataset.get("asset_name")
            if table_name:
                try:
                    cols, _, _, _ = get_table_columns(obo_ws, table_name)
                    query_columns = cols
                except Exception as e:
                    logger.error(f"Dataset '{dataset_name}': UC fallback also failed: {str(e)}")
                    continue

        uc_columns = {}
        table_names = extract_all_table_names_from_sql(sql_query)
        if "asset_name" in dataset:
            table_names.append(dataset["asset_name"])

        for table_name in table_names:
            try:
                cols, _, _, _ = get_table_columns(obo_ws, table_name)
                for col in cols:
                    uc_columns[col["name"]] = col
            except Exception as e:
                logger.debug(f"Could not get UC metadata for {table_name}: {str(e)}")

        existing_names = {c["name"] for c in columns_metadata}
        added_count = 0

        for col in query_columns:
            if col["name"] in existing_names:
                continue
            if col["name"] in uc_columns:
                uc_col = uc_columns[col["name"]]
                col["comment"] = uc_col.get("comment", "")
                col["is_measure"] = uc_col.get("is_measure", False)
            columns_metadata.append(col)
            existing_names.add(col["name"])
            added_count += 1

        logger.info(f"Dataset '{dataset_name}': Added {added_count} columns (query execution + UC enrichment)")

    logger.info(f"Total columns extracted: {len(columns_metadata)}")
    if columns_metadata:
        logger.debug(f"Column names: {[c['name'] for c in columns_metadata]}")

    return columns_metadata


def extract_columns_metadata_legacy(obo_ws: WorkspaceClient, serialized: dict) -> list:
    """
    Legacy column extraction using only Unity Catalog metadata.
    Used as fallback when warehouse_id is not available.
    """
    columns_metadata = []
    datasets = serialized.get("datasets", [])
    logger.info(f"[Legacy] Extracting columns from {len(datasets)} dataset(s)")

    for dataset in datasets:
        dataset_name = dataset.get("displayName", dataset.get("name", "unknown"))
        table_name = None

        if "asset_name" in dataset:
            table_name = dataset["asset_name"]
        elif "queryLines" in dataset:
            query = "".join(dataset.get("queryLines", []))
            table_name = extract_table_name_from_sql(query)
        elif "query" in dataset:
            query = dataset.get("query", "")
            table_name = extract_table_name_from_sql(query)

        if table_name:
            try:
                cols, _, _, _ = get_table_columns(obo_ws, table_name)
                if cols:
                    existing_names = {c["name"] for c in columns_metadata}
                    for col in cols:
                        if col["name"] not in existing_names:
                            columns_metadata.append(col)
                            existing_names.add(col["name"])
            except Exception as e:
                logger.error(f"Dataset '{dataset_name}': Failed to get columns: {str(e)}")

    return columns_metadata
