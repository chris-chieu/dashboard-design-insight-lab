"""
AI-Powered Dashboard Generator Module

This module contains the logic for automatically generating dashboards
based on natural language prompts using an LLM.

"""

import json
import random
import re
import string
import time
from typing import Dict, List, Optional, Any


def _parse_json_response(content: str) -> Dict[str, Any]:
    """Parse a JSON object out of an LLM response, stripping markdown fences."""
    text = (content or "").strip()
    if not text:
        raise json.JSONDecodeError("Empty LLM response", text, 0)
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()
    return json.loads(text)

from .widgets import (
    create_table_widget,
    create_filter_widget,
    create_bar_chart_widget,
    create_line_chart_widget,
    create_pivot_widget,
    create_counter_widget,
    create_pie_chart_widget
)


_NUMERIC_TYPE_HINTS = ("int", "bigint", "double", "decimal", "float", "long", "short", "byte", "numeric", "real")


def _norm_col(name: Any) -> str:
    """Normalize a column name for fuzzy matching (lowercase, drop non-alphanumerics)."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _build_column_resolver(all_columns: List[str]):
    """Return resolve(name) -> real column name (or None), tolerant of the model
    returning a prettified label (e.g. 'Satisfaction Level' -> 'satisfaction_level')."""
    exact = set(all_columns)
    norm_map: Dict[str, str] = {}
    for col in all_columns:
        norm_map.setdefault(_norm_col(col), col)

    def resolve(name: Any) -> Optional[str]:
        if not name:
            return None
        if name in exact:
            return name
        return norm_map.get(_norm_col(name))

    return resolve


def _normalize_suggestion(
    ai_suggestion: Dict[str, Any],
    all_columns: List[str],
    columns_types: List[Dict[str, Any]],
    is_metric_view: bool,
) -> Dict[str, Any]:
    """Resolve model-provided column names to real attributes and enforce aggregation
    rules, dropping any widget whose required column can't be resolved.

    Fixes runtime errors such as ``MEASURE("Satisfaction Level")`` (model returned a
    label, not the attribute) and prevents MEASURE()/NONE being applied to a
    non-measure column (or SUM/AVG to a non-numeric one).
    """
    resolve = _build_column_resolver(all_columns)
    measures = {c["name"] for c in (columns_types or []) if c.get("is_measure")}
    type_by_col = {c["name"]: (c.get("type") or "").lower() for c in (columns_types or [])}

    def is_measure(col: Optional[str]) -> bool:
        return col in measures

    def is_numeric(col: Optional[str]) -> bool:
        return any(h in type_by_col.get(col, "") for h in _NUMERIC_TYPE_HINTS)

    def ok_dim(col: Optional[str]) -> bool:
        """Valid for a grouping/category/filter slot: resolves and (in a metric view) is not a measure.

        A metric view forbids referencing a measure column without MEASURE(), so a measure can
        never sit in a grouping slot (that would emit a bare `col` -> METRIC_VIEW_MISSING_MEASURE).
        """
        return bool(col) and not (is_metric_view and is_measure(col))

    def value_agg(col: Optional[str], requested: Optional[str]) -> Optional[str]:
        """Aggregation for an aggregated/value slot. Returns None => the column cannot be
        aggregated here, so the caller should drop the widget.

        Metric views only allow aggregation via MEASURE() on a measure column (agg="NONE");
        a dimension cannot be COUNT/SUM-ed at all. Regular tables keep flexible aggregations.
        """
        if not col:
            return None
        if is_metric_view:
            return "NONE" if is_measure(col) else None
        requested = (requested or "COUNT").upper()
        if requested == "NONE":  # NONE (MEASURE) is meaningless off a metric view
            return "SUM" if is_numeric(col) else "COUNT"
        if requested in ("SUM", "AVG", "MAX", "MIN") and not is_numeric(col):
            return "COUNT"
        return requested

    s = dict(ai_suggestion)

    # Counters: value must be aggregatable (a measure on a metric view).
    counters = []
    for c in s.get("counters") or []:
        if not isinstance(c, dict):
            continue
        col = resolve(c.get("value_column"))
        agg = value_agg(col, c.get("aggregation"))
        if not col or agg is None:
            continue
        counters.append({**c, "value_column": col, "aggregation": agg})
    s["counters"] = counters

    # Filter (dimension)
    filt = s.get("filter")
    if isinstance(filt, dict):
        col = resolve(filt.get("column"))
        s["filter"] = {**filt, "column": col} if ok_dim(col) else None

    # Bar chart: x = aggregated value, y = dimension grouping.
    bar = s.get("bar_chart")
    if isinstance(bar, dict):
        x, y = resolve(bar.get("x_column")), resolve(bar.get("y_column"))
        # If the model put the measure on the grouping axis, swap so MEASURE() lands on x.
        if is_metric_view and x and y and is_measure(y) and not is_measure(x):
            x, y = y, x
        agg = value_agg(x, bar.get("aggregation"))
        if agg is not None and ok_dim(y):
            color = resolve(bar.get("color_column"))
            s["bar_chart"] = {
                **bar, "x_column": x, "y_column": y, "aggregation": agg,
                "color_column": color if ok_dim(color) else None,
            }
        else:
            s["bar_chart"] = None

    # Line chart: y = aggregated value, x = temporal/grouping dimension.
    line = s.get("line_chart")
    if isinstance(line, dict):
        x, y = resolve(line.get("x_column")), resolve(line.get("y_column"))
        if is_metric_view and x and y and is_measure(x) and not is_measure(y):
            x, y = y, x
        agg = value_agg(y, line.get("aggregation"))
        if ok_dim(x) and agg is not None:
            color = resolve(line.get("color_column"))
            s["line_chart"] = {
                **line, "x_column": x, "y_column": y, "aggregation": agg,
                "color_column": color if ok_dim(color) else None,
            }
        else:
            s["line_chart"] = None

    # Pie chart: value aggregated, category dimension.
    pie = s.get("pie_chart")
    if isinstance(pie, dict):
        val, cat = resolve(pie.get("value_column")), resolve(pie.get("category_column"))
        agg = value_agg(val, pie.get("aggregation"))
        if agg is not None and ok_dim(cat):
            s["pie_chart"] = {**pie, "value_column": val, "category_column": cat, "aggregation": agg}
        else:
            s["pie_chart"] = None

    # Pivot: rows = dimensions, value aggregated.
    pivot = s.get("pivot")
    if isinstance(pivot, dict):
        rows = [r for r in (resolve(rc) for rc in (pivot.get("row_columns") or [])) if ok_dim(r)]
        val = resolve(pivot.get("value_column"))
        agg = value_agg(val, pivot.get("aggregation"))
        if rows and agg is not None:
            s["pivot"] = {**pivot, "row_columns": rows, "value_column": val, "aggregation": agg}
        else:
            s["pivot"] = None

    # Table: resolve columns; metric views show dimensions only.
    table = s.get("table")
    if isinstance(table, dict):
        cols = [c for c in (resolve(tc) for tc in (table.get("columns") or [])) if c]
        if is_metric_view:
            cols = [c for c in cols if not is_measure(c)]
        s["table"] = {**table, "columns": cols} if cols else None

    return s


_AGG_EXPR_RE = re.compile(r"^\s*(MEASURE|SUM|COUNT|AVG|MAX|MIN)\s*\(", re.IGNORECASE)


def _is_agg_expr(expr: str) -> bool:
    return bool(_AGG_EXPR_RE.match(expr or ""))


def _make_sql_validator(workspace_client: Any, warehouse_id: Optional[str]):
    """Return run_sql(sql) -> bool that executes a read-only probe, or None if no warehouse."""
    if not workspace_client or not warehouse_id:
        return None

    from databricks.sdk.service.sql import StatementState

    def run_sql(sql: str) -> bool:
        try:
            resp = workspace_client.statement_execution.execute_statement(
                warehouse_id=warehouse_id, statement=sql, wait_timeout="30s"
            )
        except Exception:  # noqa: BLE001 - treat any execution error as "invalid"
            return False
        return not (resp.status and resp.status.state == StatementState.FAILED)

    return run_sql


def _validate_suggestion(
    ai_suggestion: Dict[str, Any],
    dataset: Dict[str, Any],
    run_sql,
    progress: Optional[callable] = None,
) -> Dict[str, Any]:
    """Run each proposed widget's actual query against the warehouse; drop any that fail.

    Builds throwaway widgets to reuse the real builder expressions (no SQL duplication),
    derives a representative SELECT, and executes it. Guarantees no widget with broken
    SQL is ever staged. Best-effort: if validation itself can't run, the widget is kept.
    """
    source = dataset.get("asset_name") or f"({' '.join(dataset.get('queryLines') or ['SELECT 1'])}) AS _src"
    ds = dataset.get("name", "default")

    def fields_of(widget: dict) -> List[dict]:
        qs = widget.get("queries") or []
        return qs[0]["query"]["fields"] if qs else []

    def widget_valid(widget: dict) -> bool:
        fields = fields_of(widget)
        if not fields:
            return True  # nothing to validate
        exprs = [f["expression"] for f in fields]
        agg = [e for e in exprs if _is_agg_expr(e)]
        groups = [e for e in exprs if not _is_agg_expr(e)]
        sql = f"SELECT {', '.join(exprs)} FROM {source}"
        if agg and groups:  # mixed -> aggregate query needs GROUP BY; pure projection (tables) does not
            sql += " GROUP BY " + ", ".join(groups)
        sql += " LIMIT 1"
        return run_sql(sql)

    s = dict(ai_suggestion)
    dropped = 0

    # Counters
    kept = []
    for c in s.get("counters") or []:
        w = create_counter_widget(c.get("value_column"), c.get("aggregation", "COUNT"), ds, c.get("label"))
        if widget_valid(w):
            kept.append(c)
        else:
            dropped += 1
    s["counters"] = kept

    # Single-widget slots
    if isinstance(s.get("bar_chart"), dict):
        b = s["bar_chart"]
        w = create_bar_chart_widget(
            x_column=b.get("x_column"), y_column=b.get("y_column"),
            y_aggregation=b.get("aggregation", "COUNT"), color_column=b.get("color_column") or None, dataset_name=ds,
        )
        if not widget_valid(w):
            s["bar_chart"] = None
            dropped += 1

    if isinstance(s.get("line_chart"), dict):
        l = s["line_chart"]
        w = create_line_chart_widget(
            x_column=l.get("x_column"), y_column=l.get("y_column"),
            y_aggregation=l.get("aggregation", "COUNT"), time_granularity=l.get("time_granularity", "MONTH"),
            color_column=l.get("color_column") or None, dataset_name=ds,
        )
        if not widget_valid(w):
            s["line_chart"] = None
            dropped += 1

    if isinstance(s.get("pie_chart"), dict):
        p = s["pie_chart"]
        w = create_pie_chart_widget(
            value_column=p.get("value_column"), aggregation=p.get("aggregation", "COUNT"),
            category_column=p.get("category_column"), dataset_name=ds,
        )
        if not widget_valid(w):
            s["pie_chart"] = None
            dropped += 1

    if isinstance(s.get("pivot"), dict):
        pv = s["pivot"]
        w = create_pivot_widget(
            row_columns=pv.get("row_columns", []), value_column=pv.get("value_column"),
            aggregation=pv.get("aggregation", "SUM"), dataset_name=ds,
        )
        if not widget_valid(w):
            s["pivot"] = None
            dropped += 1

    if isinstance(s.get("table"), dict):
        t = s["table"]
        w = create_table_widget(title="t", visible_columns=t.get("columns", []), dataset_name=ds, all_columns=t.get("columns", []))
        if not widget_valid(w):
            s["table"] = None
            dropped += 1

    if dropped and progress:
        progress(f"Validation dropped {dropped} widget(s) whose query failed against the warehouse")
    return s


def create_spacer_widget():
    """Create an empty text widget to use as visual spacer"""
    return {
        "name": ''.join(random.choices(string.ascii_lowercase + string.digits, k=8)),
        "multilineTextboxSpec": {
            "lines": [""]
        }
    }


def generate_dashboard_background(
    session_id: str,
    prompt: str,
    all_columns: List[str],
    columns_types: List[Dict[str, Any]],
    dataset_value: str,
    dataset: Dict[str, Any],
    llm_client: Any,
    dashboard_manager: Any,
    progress_callback: Optional[callable] = None,
    infusion_data: Optional[Dict[str, Any]] = None,
    create_dashboard: bool = True,
) -> Dict[str, Any]:
    """
    Generate dashboard using AI and return the result
    
    Args:
        session_id: Unique session identifier
        prompt: User's natural language request
        all_columns: List of available column names
        columns_types: List of column info dicts with 'name', 'type', 'is_measure'
        dataset_value: Dataset identifier
        dataset: Dataset configuration dict
        llm_client: OpenAI client instance
        dashboard_manager: DashboardManager instance
        progress_callback: Optional callback for progress updates
        infusion_data: Optional design infusion data with uiSettings
        
    Returns:
        dict: Status and dashboard details
    """
    
    def update_progress(step: str, reasoning: str = '', widget_details: List[str] = None):
        """Helper to update progress"""
        if progress_callback:
            progress_callback(step, reasoning, widget_details or [])
    
    try:
        # Small delay to ensure UI is ready
        time.sleep(0.2)
        
        # Step 1: Analyzing request
        update_progress('Step 1: Analyzing your request with AI...')
        time.sleep(0.3)
        
        # Check if this is a metric view (has asset_name instead of queryLines)
        is_metric_view = 'asset_name' in dataset
        
        # Build LLM prompt to analyze user request and suggest widgets
        # Format columns with types if available
        if columns_types and isinstance(columns_types, list):
            # Separate measure and dimension columns for metric views
            measure_columns = [col['name'] for col in columns_types if col.get('is_measure', False)]
            dimension_columns = [col['name'] for col in columns_types if not col.get('is_measure', False)]
            
            columns_with_types_str = ', '.join([f"{col['name']} ({col['type']})" for col in columns_types])
            
            if is_metric_view and measure_columns:
                columns_info = f"""METRIC VIEW - SPECIAL RULES APPLY

Available columns with types: {columns_with_types_str}

CRITICAL METRIC VIEW RULES:
1. **MEASURE COLUMNS** (pre-aggregated): {', '.join(measure_columns)}
   - These are ALREADY AGGREGATED metrics
   - For counters: Use aggregation "NONE" (not SUM/AVG/etc.)
   - For charts: Use aggregation "NONE" (not SUM/AVG/etc.)
   - The MEASURE() function will be applied automatically
   
2. **DIMENSION COLUMNS** (for grouping): {', '.join(dimension_columns)}
   - Use these for: filtering, grouping (x_column, y_column, color_column in charts)
   - Use these for: COUNT aggregations only
   - Use these for: table widgets (ONLY dimension columns, NEVER measure columns in tables!)
   
3. **Examples for Metric View**:
   - Counter: {{"value_column": "total_revenue", "aggregation": "NONE", "label": "Total Revenue"}}
   - Bar Chart: {{"x_column": "total_revenue", "y_column": "region", "aggregation": "NONE", "title": "Revenue by Region"}}
   - Line Chart: {{"x_column": "date", "y_column": "total_revenue", "aggregation": "NONE", "time_granularity": "DAY", "title": "Revenue Trend"}}
   - Table: {{"columns": ["region", "date", "customer_id"]}} <- ONLY dimension columns!
   
DO NOT use SUM/AVG/MAX/MIN on measure columns - they are already aggregated!
DO NOT include measure columns in table widgets - they require aggregation context!
"""
            else:
                columns_info = f"""Available columns with types: {columns_with_types_str}

CRITICAL: Use the column types to help you decide which columns to use:
- NUMERICAL types (bigint, double, decimal, int, float): Use for SUM/AVG/MAX/MIN aggregations in counters, bar charts, line charts
- TIMESTAMP/DATE types (timestamp, date, datetime): Use ONLY these for line chart x_column with time_granularity (date_trunc will be applied)
- INT/BIGINT columns named 'month', 'year', 'day': These are NUMERIC IDs, NOT timestamps! Do NOT use for line charts with time_granularity (will cause date_trunc errors). Use as categories in bar charts instead.
- STRING/CATEGORICAL types (string, varchar): Use for grouping, filtering, and COUNT-only aggregations"""
        else:
            columns_info = f"Available columns: {', '.join(all_columns)}"
        
        system_prompt = _build_system_prompt(columns_info)
        
        # Update progress: calling LLM
        update_progress('Step 2: Calling LLM to analyze requirements...')
        time.sleep(0.3)
        
        response = llm_client.chat.completions.create(
            model="databricks-claude-sonnet-4",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            max_tokens=4000,
        )

        raw_content = response.choices[0].message.content if response.choices else ""
        try:
            ai_suggestion = _parse_json_response(raw_content)
        except json.JSONDecodeError as exc:
            preview = (raw_content or "")[:500]
            raise json.JSONDecodeError(
                f"LLM returned non-JSON response: {exc.msg}. Preview: {preview!r}",
                exc.doc,
                exc.pos,
            )

        # Hand the parsed suggestion to the shared builder (also used by the ReAct path).
        return build_dashboard_from_suggestion(
            ai_suggestion=ai_suggestion,
            all_columns=all_columns,
            columns_types=columns_types,
            dataset=dataset,
            is_metric_view=is_metric_view,
            infusion_data=infusion_data,
            dashboard_manager=dashboard_manager,
            create_dashboard=create_dashboard,
            progress_callback=progress_callback,
        )

    except json.JSONDecodeError as e:
        update_progress(f'Failed to parse AI response: {str(e)}')
        return {
            "status": "failed",
            "error_type": "JSONDecodeError",
            "error_message": str(e)
        }

    except Exception as e:
        update_progress(f'Error: {str(e)}')
        return {
            "status": "failed",
            "error_type": type(e).__name__,
            "error_message": str(e)
        }


def build_dashboard_from_suggestion(
    ai_suggestion: Dict[str, Any],
    all_columns: List[str],
    columns_types: List[Dict[str, Any]],
    dataset: Dict[str, Any],
    is_metric_view: bool,
    dashboard_manager: Any,
    infusion_data: Optional[Dict[str, Any]] = None,
    create_dashboard: bool = True,
    progress_callback: Optional[callable] = None,
) -> Dict[str, Any]:
    """Turn a parsed ``ai_suggestion`` dict into a dashboard config (and optionally deploy it).

    This is the shared back-half of dashboard generation: it is called both by the
    legacy single-shot path (``generate_dashboard_background``) and by the ReAct
    agent (``services.dashboard_generation``). Both produce the same ``ai_suggestion``
    schema, so all widget builders and layout logic live here once.

    Args:
        ai_suggestion: Parsed widget specification (counters/filter/table/charts/...).
        all_columns: List of available column names.
        columns_types: List of column info dicts with 'name', 'type', 'is_measure'.
        dataset: Dataset configuration dict.
        is_metric_view: Whether the dataset is a metric view.
        dashboard_manager: DashboardManager instance.
        infusion_data: Optional design infusion data with uiSettings.
        create_dashboard: When False, stage the config without deploying.
        progress_callback: Optional callback for progress updates.

    Returns:
        dict: Status and dashboard details.
    """

    def update_progress(step: str, reasoning: str = '', widget_details: List[str] = None):
        if progress_callback:
            progress_callback(step, reasoning, widget_details or [])

    try:
        # Resolve model-provided column names to real attributes and enforce aggregation
        # rules (e.g. MEASURE() only on real measures) before building any widget SQL.
        ai_suggestion = _normalize_suggestion(ai_suggestion, all_columns, columns_types, is_metric_view)

        # Execute each proposed widget's query against the warehouse and drop any that fail,
        # so a broken visualization is never staged. Best-effort: skipped if no warehouse.
        sql_validator = _make_sql_validator(
            getattr(dashboard_manager, "workspace_client", None),
            getattr(dashboard_manager, "warehouse_id", None),
        )
        if sql_validator:
            try:
                update_progress('Validating widget queries against the warehouse...')
                ai_suggestion = _validate_suggestion(ai_suggestion, dataset, sql_validator, progress=update_progress)
            except Exception:
                pass  # never let validation block generation

        # Extract reasoning
        reasoning = ai_suggestion.get('reasoning', 'AI is building your dashboard based on your requirements.')
        
        # Update progress: received AI response
        update_progress('Step 3: Received AI analysis', reasoning)
        time.sleep(0.4)
        
        # Build dashboard layout
        layout = []
        current_y = 0
        widget_list = []
        widget_details = []
        table_widget_data = None
        
        # Create filter widget if suggested (top left position at x=0)
        filter_config = ai_suggestion.get('filter')
        has_filter = False
        if filter_config and isinstance(filter_config, dict):
            update_progress('Step 4: Creating filter widget...')
            if filter_config.get('reason'):
                widget_details.append(f"Filter: {filter_config.get('reason')}")
            time.sleep(0.3)
            
            filter_column = filter_config.get('column', all_columns[0])
            filter_widget = create_filter_widget(
                filter_column=filter_column,
                dataset_name=dataset['name']
            )
            layout.append({
                "widget": filter_widget,
                "position": {"x": 0, "y": 0, "width": 2, "height": 2}
            })
            has_filter = True
            widget_list.append(f"Filter on {filter_column}")
            update_progress(f'Filter widget created for {filter_column}')
        
        # Create counter widgets if suggested
        counters_config = ai_suggestion.get('counters', [])
        counter_rows = 0
        if counters_config and isinstance(counters_config, list) and len(counters_config) > 0:
            update_progress(f'Step 5: Creating {len(counters_config)} counter widget(s)...')
            time.sleep(0.3)
            
            counter_width = 2
            counter_height = 2
            num_counters = len(counters_config)
            
            for idx, counter in enumerate(counters_config):
                if counter.get('reason'):
                    widget_details.append(f"Counter: {counter.get('reason')}")
                
                counter_widget = create_counter_widget(
                    value_column=counter.get('value_column', all_columns[0]),
                    aggregation=counter.get('aggregation', 'COUNT'),
                    dataset_name=dataset['name'],
                    title=counter.get('label', None)
                )
                
                # Layout positioning
                if num_counters == 3:
                    x_position = idx * counter_width
                    y_position = 2
                else:
                    x_position = 2 + (idx % 2) * counter_width
                    y_position = (idx // 2) * counter_height
                
                layout.append({
                    "widget": counter_widget,
                    "position": {
                        "x": x_position,
                        "y": y_position,
                        "width": counter_width,
                        "height": counter_height
                    }
                })
                
                label = counter.get('label', f"{counter.get('aggregation')} of {counter.get('value_column')}")
                widget_list.append(f"Counter: {label}")
                update_progress(f'Counter created: {label}')
            
            if num_counters == 3:
                counter_rows = 2
            else:
                counter_rows = (num_counters - 1) // 2 + 1
            time.sleep(0.3)
        
        # Update current_y
        filter_height = 2 if has_filter else 0
        counter_height_total = counter_rows * 2
        current_y = max(filter_height, counter_height_total)
        
        # Add spacer widget
        if has_filter or len(counters_config) > 0:
            layout.append({
                "widget": create_spacer_widget(),
                "position": {"x": 0, "y": current_y, "width": 6, "height": 1}
            })
            current_y += 1
        
        # Prepare table widget if suggested
        table_config = ai_suggestion.get('table')
        if table_config and isinstance(table_config, dict):
            update_progress('Step 6: Preparing table widget...')
            if table_config.get('reason'):
                widget_details.append(f"Table: {table_config.get('reason')}")
            time.sleep(0.3)
            
            table_columns = table_config.get('columns', all_columns[:5])
            
            # For metric views, filter out measure columns
            if is_metric_view and columns_types:
                dimension_columns = [col['name'] for col in columns_types if not col.get('is_measure', False)]
                table_columns = [col for col in table_columns if col in dimension_columns]
            
            table_widget = create_table_widget(
                title="Data Overview",
                visible_columns=table_columns,
                dataset_name=dataset['name'],
                all_columns=all_columns
            )
            table_widget_data = {
                "widget": table_widget,
                "columns_count": len(table_columns)
            }
            widget_list.append(f"Table with {len(table_columns)} columns")
            update_progress(f'Table widget prepared with {len(table_columns)} columns')
        
        # Collect chart widgets
        chart_widgets = []
        
        # Bar chart
        bar_config = ai_suggestion.get('bar_chart')
        if bar_config and isinstance(bar_config, dict):
            update_progress('Step 7: Creating bar chart widget...')
            if bar_config.get('reason'):
                widget_details.append(f"Bar Chart: {bar_config.get('reason')}")
            time.sleep(0.3)
            
            color_col = bar_config.get('color_column')
            if color_col == "null" or not color_col:
                color_col = None
            
            bar_chart_widget = create_bar_chart_widget(
                x_column=bar_config.get('x_column', all_columns[0]),
                y_column=bar_config.get('y_column', all_columns[1]),
                y_aggregation=bar_config.get('aggregation', 'COUNT'),
                color_column=color_col,
                dataset_name=dataset['name'],
                title=bar_config.get('title', None)
            )
            description = f"Bar chart: {bar_config.get('aggregation', 'COUNT')} of {bar_config.get('x_column', 'N/A')} by {bar_config.get('y_column', 'N/A')}"
            chart_widgets.append((bar_chart_widget, 'bar', description))
            widget_list.append(description)
            update_progress(f"Bar chart created: {bar_config.get('aggregation', 'COUNT')} by {bar_config.get('y_column', 'N/A')}")
        
        # Line chart
        line_config = ai_suggestion.get('line_chart')
        if line_config and isinstance(line_config, dict):
            update_progress('Step 8: Creating line chart widget...')
            if line_config.get('reason'):
                widget_details.append(f"Line Chart: {line_config.get('reason')}")
            time.sleep(0.3)
            
            color_col = line_config.get('color_column')
            if color_col == "null" or not color_col:
                color_col = None
            
            line_chart_widget = create_line_chart_widget(
                x_column=line_config.get('x_column', all_columns[0]),
                y_column=line_config.get('y_column', all_columns[1]),
                y_aggregation=line_config.get('aggregation', 'COUNT'),
                time_granularity=line_config.get('time_granularity', 'MONTH'),
                color_column=color_col,
                dataset_name=dataset['name'],
                title=line_config.get('title', None)
            )
            description = f"Line chart: {line_config.get('aggregation', 'COUNT')} of {line_config.get('y_column', 'N/A')} over {line_config.get('x_column', 'N/A')}"
            chart_widgets.append((line_chart_widget, 'line', description))
            widget_list.append(description)
            update_progress(f"Line chart created: {line_config.get('aggregation', 'COUNT')} over time")
        
        # Pie chart
        pie_config = ai_suggestion.get('pie_chart')
        if pie_config and isinstance(pie_config, dict):
            update_progress('Step 9: Creating pie chart widget...')
            if pie_config.get('reason'):
                widget_details.append(f"Pie Chart: {pie_config.get('reason')}")
            time.sleep(0.3)
            
            pie_chart_widget = create_pie_chart_widget(
                value_column=pie_config.get('value_column', all_columns[0]),
                aggregation=pie_config.get('aggregation', 'COUNT'),
                category_column=pie_config.get('category_column', all_columns[1]),
                dataset_name=dataset['name'],
                title=pie_config.get('title', None)
            )
            description = f"Pie chart: {pie_config.get('aggregation', 'COUNT')} of {pie_config.get('value_column', 'N/A')} by {pie_config.get('category_column', 'N/A')}"
            chart_widgets.append((pie_chart_widget, 'pie', description))
            widget_list.append(description)
            update_progress(f"Pie chart created: {pie_config.get('title', 'distribution')}")
        
        # Pivot table
        pivot_config = ai_suggestion.get('pivot')
        if pivot_config and isinstance(pivot_config, dict):
            update_progress('Step 10: Creating pivot table widget...')
            if pivot_config.get('reason'):
                widget_details.append(f"Pivot: {pivot_config.get('reason')}")
            time.sleep(0.3)
            
            pivot_widget = create_pivot_widget(
                row_columns=pivot_config.get('row_columns', [all_columns[0]]),
                value_column=pivot_config.get('value_column', all_columns[1]),
                aggregation=pivot_config.get('aggregation', 'SUM'),
                dataset_name=dataset['name'],
                title=pivot_config.get('title', None)
            )
            row_cols = ', '.join(pivot_config.get('row_columns', []))
            description = f"Pivot: {pivot_config.get('aggregation', 'SUM')} of {pivot_config.get('value_column', 'N/A')} by {row_cols}"
            chart_widgets.append((pivot_widget, 'pivot', description))
            widget_list.append(description)
            update_progress(f"Pivot created: {pivot_config.get('aggregation', 'SUM')} by {row_cols}")
        
        # Position all charts using smart layout
        num_charts = len(chart_widgets)
        if num_charts == 3:
            update_progress(f'Using hero layout for 3 charts...')
            
            layout.append({
                "widget": chart_widgets[0][0],
                "position": {"x": 0, "y": current_y, "width": 6, "height": 6}
            })
            current_y += 6
            
            layout.append({
                "widget": create_spacer_widget(),
                "position": {"x": 0, "y": current_y, "width": 6, "height": 1}
            })
            current_y += 1
            
            for idx in range(1, num_charts):
                x_pos = (idx - 1) * 3
                layout.append({
                    "widget": chart_widgets[idx][0],
                    "position": {"x": x_pos, "y": current_y, "width": 3, "height": 6}
                })
            current_y += 6
        elif num_charts == 4:
            update_progress(f'Using 2x2 grid layout with spacer for 4 charts...')
            
            for idx in range(2):
                x_pos = idx * 3
                layout.append({
                    "widget": chart_widgets[idx][0],
                    "position": {"x": x_pos, "y": current_y, "width": 3, "height": 6}
                })
            current_y += 6
            
            layout.append({
                "widget": create_spacer_widget(),
                "position": {"x": 0, "y": current_y, "width": 6, "height": 1}
            })
            current_y += 1
            
            for idx in range(2, 4):
                x_pos = (idx - 2) * 3
                layout.append({
                    "widget": chart_widgets[idx][0],
                    "position": {"x": x_pos, "y": current_y, "width": 3, "height": 6}
                })
            current_y += 6
        elif num_charts > 4:
            update_progress(f'Using grid layout for {num_charts} charts...')
            for idx, (chart_widget, chart_type, desc) in enumerate(chart_widgets):
                x_pos = (idx % 2) * 3
                y_pos = current_y
                layout.append({
                    "widget": chart_widget,
                    "position": {"x": x_pos, "y": y_pos, "width": 3, "height": 6}
                })
                
                if idx % 2 == 1 or idx == num_charts - 1:
                    current_y += 6
                    if idx < num_charts - 1:
                        layout.append({
                            "widget": create_spacer_widget(),
                            "position": {"x": 0, "y": current_y, "width": 6, "height": 1}
                        })
                        current_y += 1
        elif num_charts > 0:
            update_progress(f'Using side-by-side layout for {num_charts} chart(s)...')
            for idx, (chart_widget, chart_type, desc) in enumerate(chart_widgets):
                x_pos = (idx % 2) * 3
                layout.append({
                    "widget": chart_widget,
                    "position": {"x": x_pos, "y": current_y, "width": 3, "height": 6}
                })
            current_y += 6
        
        # Add table widget at the bottom
        if table_widget_data:
            update_progress('Step 11: Adding table widget at bottom...')
            
            if num_charts > 0:
                layout.append({
                    "widget": create_spacer_widget(),
                    "position": {"x": 0, "y": current_y, "width": 6, "height": 1}
                })
                current_y += 1
            
            layout.append({
                "widget": table_widget_data["widget"],
                "position": {"x": 0, "y": current_y, "width": 6, "height": 8}
            })
            current_y += 8
            update_progress(f'Table widget added at bottom with {table_widget_data["columns_count"]} columns')
            time.sleep(0.3)
        
        # Check if at least one widget was created
        if not layout:
            update_progress('No widgets were suggested by AI')
            return {
                "status": "no_widgets_suggested",
                "error": "AI did not suggest any widgets"
            }
        
        # Build dashboard configuration
        update_progress('Step 12: Building dashboard configuration...')
        time.sleep(0.3)
        
        dashboard_config = {
            "datasets": [dataset],
            "pages": [{
                "name": "ab333341",
                "displayName": "Overview",
                "layout": layout,
                "pageType": "PAGE_TYPE_CANVAS"
            }]
        }
        
        # Add uiSettings from design infusion if available
        if infusion_data and isinstance(infusion_data, dict) and 'uiSettings' in infusion_data:
            dashboard_config['uiSettings'] = infusion_data['uiSettings']
            update_progress('Applied design infusion theme')
            time.sleep(0.2)
        
        # Generate dashboard name
        dashboard_name = ai_suggestion.get('dashboard_name', 'AI Generated Dashboard')
        random_suffix = ''.join(random.choices(string.ascii_lowercase + string.digits, k=6))
        dashboard_name = f"{dashboard_name} ({random_suffix})"
        
        update_progress(f'Dashboard name: {dashboard_name}')
        time.sleep(0.3)

        if not create_dashboard:
            update_progress('Step 13: Configuration ready (deployment deferred to confirm step).')
            return {
                "status": "success",
                "dashboard_id": None,
                "dashboard_name": dashboard_name,
                "dashboard_url": None,
                "embed_url": None,
                "reasoning": reasoning,
                "widgets_created": widget_list,
                "widget_details": widget_details,
                "ai_suggestion": ai_suggestion,
                "dashboard_config": dashboard_config,
            }

        # Deploy dashboard
        update_progress('Step 13: Deploying dashboard to Databricks...')
        time.sleep(0.3)

        start_time = time.time()
        dashboard_id = dashboard_manager.create_dashboard(dashboard_config, dashboard_name)
        elapsed = time.time() - start_time

        update_progress(f'Step 13.1: Dashboard created (ID: {dashboard_id})')
        time.sleep(0.2)

        update_progress('Step 13.2: Generating embed URL...')
        start_time = time.time()
        embed_url = dashboard_manager.get_embed_url(dashboard_id)
        elapsed = time.time() - start_time

        # Construct the actual dashboard URL
        workspace_url = dashboard_manager.workspace_client.config.host
        dashboard_url = f"{workspace_url}/dashboardsv3/{dashboard_id}"

        update_progress('Step 14: Dashboard deployed successfully!')

        return {
            "status": "success",
            "dashboard_id": dashboard_id,
            "dashboard_name": dashboard_name,
            "dashboard_url": dashboard_url,
            "embed_url": embed_url,
            "reasoning": reasoning,
            "widgets_created": widget_list,
            "widget_details": widget_details,
            "ai_suggestion": ai_suggestion,
            "dashboard_config": dashboard_config
        }
        
    except json.JSONDecodeError as e:
        update_progress(f'Failed to parse AI response: {str(e)}')
        return {
            "status": "failed",
            "error_type": "JSONDecodeError",
            "error_message": str(e)
        }
        
    except Exception as e:
        update_progress(f'Error: {str(e)}')
        return {
            "status": "failed",
            "error_type": type(e).__name__,
            "error_message": str(e)
        }


def _build_system_prompt(columns_info: str) -> str:
    """Build the system prompt for dashboard generation"""
    return f"""You are a data dashboard expert. Your task is to design a visually comfortable, well-organized dashboard.

## STEP 1: STRATEGIC PLANNING

First, analyze the user's request and decide:
1. **Widget Selection**: Which widgets are needed to fulfill the request?
   - How many widgets total? (Aim for 4-8 widgets for visual comfort)
   - Which types? (Counters, filters, charts, tables)
   - What is the priority/importance of each widget?

2. **Layout Strategy**: Plan the visual hierarchy
   - **Top Priority (Top area)**: High-level KPIs and key metrics
   - **Middle Priority (Middle area)**: Trends, comparisons, and explanatory charts
   - **Lower Priority (Bottom area)**: Detailed tables, logs, or drill-down data

3. **Visual Comfort Principles**:
   - Use a simple grid layout (avoid clutter)
   - Maintain clear hierarchy (most important -> top-left)
   - Provide adequate whitespace (don't overcrowd)
   - Follow natural eye scanning: left-to-right, top-to-bottom
   - **Filter widget**: ALWAYS at top-left position (x=0, y=0) if needed

## STEP 2: WIDGET SPECIFICATION

{columns_info}

Now, provide your response in JSON format with the following structure:
{{
    "reasoning": "Explain your strategic approach in numbered sections: (1) What the user needs (2) Which widgets you selected and why (3) Your layout strategy for visual comfort and hierarchy (4) How this design helps the user",
    "counters": [
        {{
            "value_column": "column_to_aggregate",
            "aggregation": "COUNT (for any column) | SUM|AVG|MAX|MIN (ONLY if numerical)",
            "label": "REQUIRED: Short descriptive title",
            "reason": "Why this KPI helps the user"
        }}
    ] OR [],
    "filter": {{
        "column": "categorical_column_for_filtering",
        "reason": "Why this filter helps the user"
    }} OR null,
    "table": {{
        "columns": ["column1", "column2", ...],
        "reason": "Why this table helps the user"
    }} OR null,
    "bar_chart": {{
        "x_column": "column_to_aggregate",
        "y_column": "categorical_grouping_column",
        "aggregation": "COUNT (for any column) | SUM|AVG|MAX|MIN (ONLY if x_column is numerical)",
        "color_column": "optional_categorical_column_or_null",
        "title": "REQUIRED: Descriptive title",
        "reason": "Why this chart helps the user"
    }} OR null,
    "line_chart": {{
        "x_column": "temporal_date_column_with_TIMESTAMP_or_DATE_type",
        "y_column": "column_to_aggregate",
        "aggregation": "COUNT (for any column) | SUM|AVG|MAX|MIN (ONLY if y_column is numerical)",
        "time_granularity": "YEAR|QUARTER|MONTH|WEEK|DAY|HOUR",
        "color_column": "optional_categorical_column_or_null",
        "title": "REQUIRED: Descriptive title",
        "reason": "Why this chart helps the user"
    }} OR null,
    "pie_chart": {{
        "value_column": "column_to_aggregate",
        "aggregation": "COUNT (for any column) | SUM|AVG|MAX|MIN (ONLY if value_column is numerical)",
        "category_column": "categorical_column_for_slices",
        "title": "REQUIRED: Descriptive title",
        "reason": "Why this pie chart helps the user"
    }} OR null,
    "pivot": {{
        "row_columns": ["dimension1", "dimension2"],
        "value_column": "column_to_aggregate",
        "aggregation": "COUNT (for any column) | SUM|AVG|MAX|MIN (ONLY for numerical columns)",
        "title": "REQUIRED: Descriptive title",
        "reason": "Why this pivot helps the user"
    }} OR null,
    "dashboard_name": "descriptive name for dashboard"
}}

WIDGET SELECTION GUIDELINES:
- ONLY include widgets that are relevant to the user's request
- Aim for 4-8 widgets total for visual comfort (avoid overcrowding)
- Set unused widgets to null (or empty array for counters)
- Prioritize widgets by importance: KPIs -> Charts -> Tables

## REMEMBER: DESIGN FOR VISUAL COMFORT
- Don't overcrowd: 4-8 widgets is ideal
- Clear hierarchy: Important info at top, details at bottom
- Adequate spacing: Let the dashboard breathe
- Natural flow: Left-to-right, top-to-bottom scanning pattern
- User-first: What does the user need to see FIRST?"""
