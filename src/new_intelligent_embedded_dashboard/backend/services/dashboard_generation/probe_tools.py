"""
Read-only SQL probing tools for the ReAct dashboard generator.

Each tool issues a single (or small fixed number of) read-only query against the
target table via the SQL warehouse, mirroring the call pattern in
``routes/tables.py``. A per-run query budget bounds latency: once exhausted, the
tools refuse further queries and tell the agent to finalize.
"""

import logging
from typing import Any, Dict, List, Optional

from databricks.sdk.service.sql import StatementState

logger = logging.getLogger(__name__)

_NUMERIC_HINTS = ("int", "bigint", "double", "decimal", "float", "long", "short", "byte", "numeric", "real")


class ProbeRunner:
    """Runs budgeted, read-only profiling queries against a single table."""

    def __init__(
        self,
        workspace_client: Any,
        warehouse_id: str,
        table_name: str,
        columns_types: Optional[List[Dict[str, Any]]] = None,
        is_metric_view: bool = False,
        query_budget: int = 10,
    ):
        self.ws = workspace_client
        self.warehouse_id = warehouse_id
        self.table_name = table_name
        self.columns_types = columns_types or []
        self.is_metric_view = is_metric_view
        self.query_budget = query_budget
        self.queries_used = 0

        catalog, schema, table = table_name.split(".")
        self._fqn = f"`{catalog}`.`{schema}`.`{table}`"
        self._types = {c["name"]: c for c in self.columns_types}
        self._dimensions = [c["name"] for c in self.columns_types if not c.get("is_measure")]

    # ------------------------------------------------------------------
    # Budget / execution
    # ------------------------------------------------------------------
    def budget_remaining(self) -> int:
        return max(0, self.query_budget - self.queries_used)

    def _execute(self, sql: str) -> Dict[str, Any]:
        if self.queries_used >= self.query_budget:
            return {
                "error": f"Query budget exhausted ({self.query_budget} queries used). "
                "Stop probing and call finalize_dashboard now."
            }
        self.queries_used += 1
        logger.info("ProbeRunner query %d/%d: %s", self.queries_used, self.query_budget, sql)
        try:
            resp = self.ws.statement_execution.execute_statement(
                warehouse_id=self.warehouse_id,
                statement=sql,
                wait_timeout="30s",
            )
        except Exception as e:  # noqa: BLE001 - surface as observation, never crash the loop
            return {"error": f"Query failed: {e}"}

        if resp.status and resp.status.state == StatementState.FAILED:
            err = str(resp.status.error) if resp.status.error else "Unknown error"
            return {"error": f"Query failed: {err}"}

        cols: List[str] = []
        if resp.manifest and resp.manifest.schema and resp.manifest.schema.columns:
            cols = [c.name for c in resp.manifest.schema.columns]
        rows: List[List[Any]] = []
        if resp.result and resp.result.data_array:
            rows = resp.result.data_array
        return {"columns": cols, "rows": rows}

    @staticmethod
    def _rows_as_dicts(res: Dict[str, Any]) -> List[Dict[str, Any]]:
        if "error" in res:
            return []
        cols = res.get("columns", [])
        return [dict(zip(cols, row)) for row in res.get("rows", [])]

    def _is_numeric(self, column_name: str) -> bool:
        meta = self._types.get(column_name, {})
        ctype = (meta.get("type") or "").lower()
        return any(h in ctype for h in _NUMERIC_HINTS)

    # ------------------------------------------------------------------
    # Tools
    # ------------------------------------------------------------------
    def table_overview(self, sample_rows: int = 3) -> Dict[str, Any]:
        """Row count (non-metric-view) + a few sample rows to ground the agent."""
        sample_rows = max(1, min(int(sample_rows or 3), 5))
        result: Dict[str, Any] = {"table": self.table_name, "is_metric_view": self.is_metric_view}

        if self.is_metric_view:
            # Metric views can't be SELECT *'d directly; sample dimension columns only.
            dims = self._dimensions[:8]
            if dims:
                col_list = ", ".join(f"`{c}`" for c in dims)
                sample = self._execute(f"SELECT {col_list} FROM {self._fqn} LIMIT {sample_rows}")
                result["sample_dimension_rows"] = self._rows_as_dicts(sample) if "error" not in sample else sample
            result["note"] = (
                "Metric view: measures are pre-aggregated (use MEASURE() / aggregation NONE). "
                "Row counts are not meaningful here."
            )
            return result

        count = self._execute(f"SELECT COUNT(*) AS row_count FROM {self._fqn}")
        count_rows = self._rows_as_dicts(count)
        result["row_count"] = count_rows[0].get("row_count") if count_rows else count
        sample = self._execute(f"SELECT * FROM {self._fqn} LIMIT {sample_rows}")
        result["sample_rows"] = self._rows_as_dicts(sample) if "error" not in sample else sample
        return result

    def profile_column(self, column_name: str) -> Dict[str, Any]:
        """Cardinality, null rate, range (numeric) or top values (categorical)."""
        if not column_name or column_name not in self._types:
            return {
                "error": f"Unknown column '{column_name}'. Use only columns listed in the prompt metadata."
            }
        meta = self._types[column_name]
        col = f"`{column_name}`"

        if meta.get("is_measure"):
            res = self._execute(f"SELECT MEASURE({col}) AS measure_value FROM {self._fqn}")
            rows = self._rows_as_dicts(res)
            return {
                "column": column_name,
                "is_measure": True,
                "measure_value": rows[0].get("measure_value") if rows else res,
                "note": "Pre-aggregated measure. Use aggregation NONE in widgets.",
            }

        if self._is_numeric(column_name):
            res = self._execute(
                f"SELECT COUNT(*) AS total, COUNT(DISTINCT {col}) AS distinct_count, "
                f"SUM(CASE WHEN {col} IS NULL THEN 1 ELSE 0 END) AS null_count, "
                f"MIN({col}) AS min_value, MAX({col}) AS max_value, AVG({col}) AS avg_value "
                f"FROM {self._fqn}"
            )
            rows = self._rows_as_dicts(res)
            if not rows:
                return {"column": column_name, **res}
            r = rows[0]
            total = _to_int(r.get("total"))
            return {
                "column": column_name,
                "type": meta.get("type"),
                "numeric": True,
                "distinct_count": _to_int(r.get("distinct_count")),
                "null_count": _to_int(r.get("null_count")),
                "null_pct": _pct(r.get("null_count"), total),
                "min": r.get("min_value"),
                "max": r.get("max_value"),
                "avg": r.get("avg_value"),
                "looks_like_id": _looks_like_id(_to_int(r.get("distinct_count")), total),
            }

        base = self._execute(
            f"SELECT COUNT(*) AS total, COUNT(DISTINCT {col}) AS distinct_count, "
            f"SUM(CASE WHEN {col} IS NULL THEN 1 ELSE 0 END) AS null_count FROM {self._fqn}"
        )
        rows = self._rows_as_dicts(base)
        if not rows:
            return {"column": column_name, **base}
        r = rows[0]
        total = _to_int(r.get("total"))
        distinct = _to_int(r.get("distinct_count"))
        out = {
            "column": column_name,
            "type": meta.get("type"),
            "numeric": False,
            "distinct_count": distinct,
            "null_count": _to_int(r.get("null_count")),
            "null_pct": _pct(r.get("null_count"), total),
            "high_cardinality": distinct is not None and distinct > 50,
            "looks_like_id": _looks_like_id(distinct, total),
        }
        # Only fetch top values when the column is plausibly a good grouping/slice dimension.
        if distinct is not None and distinct <= 50 and self.budget_remaining() > 0:
            top = self._execute(
                f"SELECT {col} AS value, COUNT(*) AS freq FROM {self._fqn} "
                f"WHERE {col} IS NOT NULL GROUP BY {col} ORDER BY freq DESC LIMIT 10"
            )
            out["top_values"] = self._rows_as_dicts(top) if "error" not in top else top
        return out

    def run_query(self, select_statement: str) -> Dict[str, Any]:
        """Guarded free-form read-only SELECT to sanity-check a candidate metric."""
        sql = (select_statement or "").strip().rstrip(";").strip()
        low = sql.lower()
        if not (low.startswith("select") or low.startswith("with")):
            return {"error": "Only SELECT / WITH queries are allowed."}
        if ";" in sql:
            return {"error": "Only a single statement is allowed (no ';')."}
        forbidden = ("insert ", "update ", "delete ", "drop ", "alter ", "create ", "merge ", "truncate ", "grant ", "revoke ", "copy ")
        if any(k in f" {low} " for k in forbidden):
            return {"error": "Only read-only queries are allowed."}
        if " limit " not in f" {low} ":
            sql = f"{sql} LIMIT 50"
        res = self._execute(sql)
        if "error" in res:
            return res
        return {"columns": res["columns"], "rows": res["rows"][:50]}


# ----------------------------------------------------------------------
# Small numeric helpers (SDK returns values as strings)
# ----------------------------------------------------------------------
def _to_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _pct(part: Any, whole: Optional[int]) -> Optional[float]:
    p, w = _to_int(part), whole
    if p is None or not w:
        return None
    return round(100.0 * p / w, 2)


def _looks_like_id(distinct: Optional[int], total: Optional[int]) -> bool:
    """Heuristic: near-unique columns are identifiers, not metrics to aggregate."""
    if not distinct or not total:
        return False
    return distinct >= max(total * 0.9, total - 5)
