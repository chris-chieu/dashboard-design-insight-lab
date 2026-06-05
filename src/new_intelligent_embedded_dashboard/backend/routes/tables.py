import json

from fastapi import APIRouter, Depends, HTTPException, Query, Path
from typing import Annotated

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

from ..config import conf
from ..models import (
    TableInfo,
    TableMetadata,
    ColumnInfo,
    PermissionCheckResponse,
    TableListResponse,
)
from ..dependencies import get_obo_ws
from ..runtime import rt

router = APIRouter()


def _show_catalogs(ws: WorkspaceClient) -> list[str]:
    resp = ws.statement_execution.execute_statement(
        warehouse_id=conf.databricks.warehouse_id,
        statement="SHOW CATALOGS",
        wait_timeout="30s",
    )
    if resp.status and resp.status.state == StatementState.FAILED:
        err = str(resp.status.error) if resp.status.error else "Unknown error"
        raise RuntimeError(err)
    rows = resp.result.data_array if (resp.result and resp.result.data_array) else []
    return sorted(r[0] for r in rows if r and r[0])


@router.get("/catalogs", operation_id="listCatalogs")
def list_catalogs(
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """List catalogs the signed-in user can access.

    Runs `SHOW CATALOGS` on the SQL warehouse under the user's on-behalf-of token (the
    `sql` user-API scope covers this and results respect the user's Unity Catalog grants).
    Falls back to the app's service-principal client if the OBO call can't run (e.g. the
    user hasn't authorized the app's scopes yet), so the picker is never just an error.
    """
    try:
        return {"catalogs": _show_catalogs(obo_ws)}
    except Exception as obo_err:
        try:
            return {"catalogs": _show_catalogs(rt.ws)}
        except Exception as sp_err:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to list catalogs (obo: {obo_err}; service principal: {sp_err})",
            )


@router.get("/schemas", operation_id="listSchemas")
def list_schemas(
    catalog: Annotated[str, Query(description="Unity Catalog name")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """List all schemas in a catalog"""
    try:
        schemas = sorted(
            s.name for s in obo_ws.schemas.list(catalog_name=catalog) if s.name
        )
        return {"catalog": catalog, "schemas": schemas}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list schemas: {str(e)}")


@router.get("/tables", response_model=TableListResponse, operation_id="listTables")
def list_tables(
    catalog: Annotated[str, Query(description="Unity Catalog name")],
    schema: Annotated[str, Query(description="Schema name")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """List all tables in a catalog/schema"""
    try:
        tables = []
        for table in obo_ws.tables.list(catalog_name=catalog, schema_name=schema):
            table_type = str(table.table_type).upper() if table.table_type else "UNKNOWN"
            tables.append(
                TableInfo(
                    catalog=table.catalog_name,
                    schema=table.schema_name,
                    table=table.name,
                    table_type=table_type,
                    user_has_permission=True,
                )
            )
        return TableListResponse(tables=sorted(tables, key=lambda t: t.table), catalog=catalog, schema=schema)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list tables: {str(e)}")


@router.get(
    "/tables/{catalog}/{schema}/{table}/permissions",
    response_model=PermissionCheckResponse,
    operation_id="checkTablePermission",
)
def check_table_permission(
    catalog: Annotated[str, Path(description="Catalog name")],
    schema: Annotated[str, Path(description="Schema name")],
    table: Annotated[str, Path(description="Table name")],
    warehouse_id: Annotated[str, Query(description="SQL Warehouse ID")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Check if user has permission to access a table"""
    full_table_name = f"{catalog}.{schema}.{table}"

    try:
        table_info = obo_ws.tables.get(full_name=full_table_name)

        is_metric_view = False
        test_query = f"SELECT * FROM `{catalog}`.`{schema}`.`{table}` LIMIT 1"

        if table_info.columns:
            for col in table_info.columns:
                if hasattr(col, "type_json") and col.type_json:
                    try:
                        type_data = json.loads(col.type_json) if isinstance(col.type_json, str) else col.type_json
                        metadata = type_data.get("metadata", {})
                        if metadata.get("metric_view.type") == "measure":
                            is_metric_view = True
                            break
                    except Exception:
                        pass

        if is_metric_view and table_info.columns:
            first_dimension = None
            first_measure = None

            for col in table_info.columns:
                is_measure = False
                if hasattr(col, "type_json") and col.type_json:
                    try:
                        type_data = json.loads(col.type_json) if isinstance(col.type_json, str) else col.type_json
                        metadata = type_data.get("metadata", {})
                        is_measure = metadata.get("metric_view.type") == "measure"
                    except Exception:
                        pass

                if is_measure and not first_measure:
                    first_measure = col.name
                elif not is_measure and not first_dimension:
                    first_dimension = col.name

                if first_measure and first_dimension:
                    break

            if first_measure and first_dimension:
                test_query = f"SELECT {first_dimension}, MEASURE({first_measure}) FROM `{catalog}`.`{schema}`.`{table}` GROUP BY {first_dimension} LIMIT 1"
            elif first_measure:
                test_query = f"SELECT MEASURE({first_measure}) FROM `{catalog}`.`{schema}`.`{table}` LIMIT 1"

        response = obo_ws.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=test_query,
            wait_timeout="30s",
        )

        if response.status and response.status.state == StatementState.FAILED:
            error_msg = str(response.status.error) if response.status.error else "Unknown error"
            return PermissionCheckResponse(
                has_permission=False,
                table_name=full_table_name,
                error_message=error_msg,
            )

        return PermissionCheckResponse(has_permission=True, table_name=full_table_name)

    except Exception as e:
        error_msg = str(e)
        has_permission = "INSUFFICIENT_PERMISSIONS" not in error_msg and "does not have" not in error_msg.lower()
        return PermissionCheckResponse(
            has_permission=has_permission,
            table_name=full_table_name,
            error_message=error_msg if not has_permission else None,
        )


@router.get(
    "/tables/{catalog}/{schema}/{table}/metadata",
    response_model=TableMetadata,
    operation_id="getTableMetadata",
)
def get_table_metadata(
    catalog: Annotated[str, Path(description="Catalog name")],
    schema: Annotated[str, Path(description="Schema name")],
    table: Annotated[str, Path(description="Table name")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
):
    """Get detailed table metadata including columns"""
    full_table_name = f"{catalog}.{schema}.{table}"

    try:
        table_info = obo_ws.tables.get(full_name=full_table_name)
        table_description = table_info.comment if hasattr(table_info, "comment") and table_info.comment else None

        is_metric_view = False
        columns = []

        if table_info.columns:
            for col in table_info.columns:
                col_type = col.type_name if hasattr(col, "type_name") else col.type_text

                is_measure = False
                if hasattr(col, "type_json") and col.type_json:
                    try:
                        type_data = json.loads(col.type_json) if isinstance(col.type_json, str) else col.type_json
                        metadata = type_data.get("metadata", {})
                        metric_view_type = metadata.get("metric_view.type", "")
                        if metric_view_type == "measure":
                            is_measure = True
                            is_metric_view = True
                    except Exception:
                        pass

                columns.append(
                    ColumnInfo(
                        name=col.name,
                        data_type=col_type if col_type and col_type != "NONE" else ("MEASURE" if is_measure else "STRING"),
                        comment=col.comment if hasattr(col, "comment") and col.comment else None,
                        is_measure=is_measure,
                    )
                )

        return TableMetadata(
            catalog=catalog,
            schema=schema,
            table=table,
            table_description=table_description,
            columns=columns,
            is_metric_view=is_metric_view,
        )
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Table not found: {str(e)}")
