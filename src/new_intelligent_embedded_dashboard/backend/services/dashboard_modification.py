"""
Dashboard Modification Service

This module handles AI-powered modification of existing dashboards.
It analyzes the current dashboard configuration, understands user modification requests,
and generates updated configurations with new/modified/removed widgets.
"""

import json
import random
import re
import string
from typing import Any, Dict, List, Optional, Tuple

from ..logger import logger
from .widgets import (
    create_table_widget,
    create_filter_widget,
    create_bar_chart_widget,
    create_line_chart_widget,
    create_pivot_widget,
    create_counter_widget,
    create_pie_chart_widget,
    create_text_widget,
)


def create_spacer_widget() -> Dict[str, Any]:
    """Create an empty text widget to use as visual spacer"""
    return {
        "name": ''.join(random.choices(string.ascii_lowercase + string.digits, k=8)),
        "multilineTextboxSpec": {
            "lines": [""]
        }
    }


def _extract_current_widgets(dashboard_config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extract information about current widgets from dashboard config.
    
    Args:
        dashboard_config: The serialized dashboard configuration
        
    Returns:
        List of widget information dictionaries
    """
    widgets = []
    pages = dashboard_config.get("pages", [])
    
    for page in pages:
        page_name = page.get("displayName", "Page")
        layout = page.get("layout", [])
        
        for layout_item in layout:
            widget = layout_item.get("widget", {})
            position = layout_item.get("position", {})
            
            # Extract widget details
            spec = widget.get("spec", {})
            widget_type = spec.get("widgetType", "unknown")
            frame = spec.get("frame", {})
            title = frame.get("title", "")
            encodings = spec.get("encodings", {})
            
            # Extract query info
            queries = widget.get("queries", [])
            dataset_name = None
            fields = []
            if queries:
                query = queries[0].get("query", {})
                dataset_name = query.get("datasetName")
                fields = query.get("fields", [])
            
            # Check for multilineTextboxSpec (spacer/text widget)
            is_text_widget = "multilineTextboxSpec" in widget
            
            widgets.append({
                "widget_name": widget.get("name", ""),
                "widget_type": widget_type if not is_text_widget else "text",
                "title": title,
                "page": page_name,
                "position": position,
                "encodings": encodings,
                "dataset_name": dataset_name,
                "fields": fields,
                "is_spacer": is_text_widget and not title,
            })
    
    return widgets


def _extract_datasets(dashboard_config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract datasets from dashboard config."""
    return dashboard_config.get("datasets", [])


def _get_columns_from_dataset(dataset: Dict[str, Any]) -> List[str]:
    """Extract column names from a dataset's query."""
    columns = []
    
    # For table-based datasets
    query_lines = dataset.get("queryLines", [])
    if query_lines:
        # Try to parse SELECT columns from query
        query = " ".join(query_lines)
        if "SELECT" in query.upper():
            # Simple extraction - more complex queries may need better parsing
            pass
    
    # For metric views / asset-based datasets
    if "asset_name" in dataset:
        # Columns would come from table metadata
        pass
    
    return columns


def _build_modification_system_prompt(
    current_widgets: List[Dict[str, Any]],
    datasets: List[Dict[str, Any]],
    columns_metadata: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Build the system prompt for dashboard modification LLM call.
    
    Args:
        current_widgets: List of widget information from dashboard
        datasets: List of dataset configurations from dashboard
        columns_metadata: List of column metadata dicts with 'name', 'type', 'comment', 'is_measure'
    """
    
    # Format current widgets for context - include widget_name for reliable identification
    widgets_summary = []
    for idx, w in enumerate(current_widgets):
        if w.get("is_spacer"):
            continue
        
        # Build widget identifier with all available info
        widget_name = w.get("widget_name", f"widget_{idx}")
        title = w.get("title", "")
        pos = w.get("position", {})
        pos_str = f"x={pos.get('x', 0)}, y={pos.get('y', 0)}, w={pos.get('width', 2)}, h={pos.get('height', 2)}"
        
        # Primary line with name and type
        widget_info = f"- [{widget_name}] {w['widget_type'].upper()}"
        if title:
            widget_info += f": \"{title}\""
        else:
            widget_info += ": (no title)"
        widget_info += f" | position: ({pos_str})"
        
        # Add field/encoding info
        if w.get("encodings"):
            encodings = w["encodings"]
            encoding_parts = []
            if "x" in encodings:
                encoding_parts.append(f"x={encodings['x'].get('fieldName', 'N/A')}")
            if "y" in encodings:
                encoding_parts.append(f"y={encodings['y'].get('fieldName', 'N/A')}")
            if "value" in encodings:
                encoding_parts.append(f"value={encodings['value'].get('fieldName', 'N/A')}")
            if "rows" in encodings:
                row_fields = [r.get('fieldName', 'N/A') for r in encodings.get('rows', [])]
                encoding_parts.append(f"rows={row_fields}")
            if encoding_parts:
                widget_info += f" | fields: {', '.join(encoding_parts)}"
        
        widgets_summary.append(widget_info)
    
    current_widgets_str = "\n".join(widgets_summary) if widgets_summary else "No widgets found"
    
    # Format datasets
    datasets_info = []
    is_metric_view = False
    for ds in datasets:
        ds_name = ds.get("name", "unknown")
        if "asset_name" in ds:
            datasets_info.append(f"- {ds_name}: Metric View from {ds['asset_name']}")
            is_metric_view = True
        else:
            query_lines = ds.get("queryLines", [])
            query_preview = " ".join(query_lines)[:100] + "..." if query_lines else "N/A"
            datasets_info.append(f"- {ds_name}: Query: {query_preview}")
    
    datasets_str = "\n".join(datasets_info) if datasets_info else "No datasets found"
    
    # Format columns with types and comments
    if columns_metadata and isinstance(columns_metadata, list) and len(columns_metadata) > 0:
        measure_columns = [col['name'] for col in columns_metadata if col.get('is_measure', False)]
        dimension_columns = [col['name'] for col in columns_metadata if not col.get('is_measure', False)]
        
        # Build detailed column info with types and comments
        columns_detail_lines = []
        for col in columns_metadata:
            col_name = col.get('name', 'unknown')
            col_type = col.get('type', 'unknown')
            col_comment = col.get('comment', '')
            is_measure = col.get('is_measure', False)
            
            marker = "[MEASURE]" if is_measure else "[DIMENSION]"
            if col_comment and col_comment != "No description available":
                columns_detail_lines.append(f"  - {col_name} ({col_type}) {marker}: {col_comment}")
            else:
                columns_detail_lines.append(f"  - {col_name} ({col_type}) {marker}")
        
        columns_str = "\n".join(columns_detail_lines)
        
        # Build column type guidance based on whether it's a metric view
        if is_metric_view and measure_columns:
            column_type_guidance = f"""
## COLUMN TYPE GUIDANCE (METRIC VIEW)

**MEASURE COLUMNS** (pre-aggregated): {', '.join(measure_columns)}
- These are ALREADY AGGREGATED metrics
- For counters/charts: Use aggregation "NONE" (applies MEASURE() function)
- NEVER use SUM/AVG/COUNT on measure columns - this would double-aggregate!

**DIMENSION COLUMNS** (for grouping/filtering): {', '.join(dimension_columns)}
- Use for: filtering, grouping (x_column, y_column, color_column in charts)
- Use for: COUNT aggregations only
- Use for: table widgets (ONLY dimension columns in tables!)"""
        else:
            column_type_guidance = """
## COLUMN TYPE GUIDANCE

Use column types to choose appropriate aggregations:
- **NUMERIC types** (BIGINT, DOUBLE, DECIMAL, INT, FLOAT): Use for SUM/AVG/MAX/MIN aggregations
- **TIMESTAMP/DATE types**: Use for line chart x_column with time_granularity
- **STRING/CATEGORICAL types**: Use for grouping, filtering, and COUNT-only aggregations
- **INT/BIGINT columns named 'month', 'year', 'day'**: These are NUMERIC IDs, NOT timestamps! Use as categories, not for time_granularity."""
    else:
        columns_str = "Column metadata not available"
        column_type_guidance = ""
    
    return f"""You are a dashboard modification expert. You analyze existing dashboards and generate modification plans based on user requests.

## CURRENT DASHBOARD STATE

**Existing Widgets:**
{current_widgets_str}

**Datasets:**
{datasets_str}

**Available Columns (with types and descriptions):**
{columns_str}
{column_type_guidance}

## YOUR TASK

Analyze the user's modification request and generate a plan to update the dashboard. You can:
1. **ADD** new widgets (counters, charts, tables, filters)
2. **REMOVE** existing widgets
3. **MODIFY** existing widgets (replace with new configuration)

## WIDGET IDENTIFICATION

Each widget in the dashboard has:
- **widget_name**: Unique internal ID (e.g., "pivot_facility_name") - MOST RELIABLE
- **title**: Display title (may be empty for some widgets)
- **position**: Grid coordinates (x, y, width, height)

When targeting widgets for REMOVE or MODIFY, use widget_name for reliable identification.

## RESPONSE FORMAT

Respond with valid JSON in this structure:
{{
    "reasoning": "Explain what modifications you will make and why, including: (1) Understanding of current dashboard (2) What the user wants to change (3) Your modification strategy (4) Expected outcome",
    "modifications": {{
        "add": [
            {{
                "widget_type": "counter|bar_chart|line_chart|pie_chart|table|filter|pivot",
                "config": {{
                    // Widget-specific configuration (see below)
                }},
                "position": {{"x": 0, "y": 0, "width": 2, "height": 2}},
                "reason": "Why adding this widget helps"
            }}
        ],
        "remove": [
            {{
                "widget_name": "exact_widget_name from list above",
                "reason": "Why removing this widget"
            }}
        ],
        "modify": [
            {{
                "widget_name": "exact_widget_name from list above",
                "widget_type": "counter|bar_chart|line_chart|pie_chart|table|filter|pivot",
                "new_config": {{
                    // Complete widget configuration (see specs below)
                }},
                "position": {{"x": 0, "y": 0, "width": 2, "height": 2}},
                "reason": "Why modifying this widget"
            }}
        ]
    }},
    "columns": [
        {{
            "displayName": "new_column_name",
            "expression": "timediff(MINUTE, created_time, resolution_time)",
            "description": "Time to resolution in minutes"
        }}
    ],
    "layout_adjustments": {{
        "reposition": [
            {{
                "title": "Widget title",
                "new_position": {{"x": 0, "y": 0, "width": 3, "height": 4}}
            }}
        ]
    }},
    "summary": "Brief summary of all changes"
}}

## WIDGET CONFIGURATION SPECS

**Counter:**
{{
    "value_column": "column_name",
    "aggregation": "COUNT|SUM|AVG|MAX|MIN|NONE",
    "title": "Counter Title"
}}

**Bar Chart:**
{{
    "x_column": "measure_column",
    "y_column": "category_column",
    "aggregation": "COUNT|SUM|AVG|MAX|MIN|NONE",
    "color_column": "optional_category_column or null",
    "title": "Chart Title"
}}

**Line Chart:**
{{
    "x_column": "date_column",
    "y_column": "measure_column",
    "aggregation": "COUNT|SUM|AVG|MAX|MIN|NONE",
    "time_granularity": "YEAR|QUARTER|MONTH|WEEK|DAY|HOUR",
    "color_column": "optional_category_column or null",
    "title": "Chart Title"
}}

**Pie Chart:**
{{
    "value_column": "measure_column",
    "aggregation": "COUNT|SUM|AVG|MAX|MIN|NONE",
    "category_column": "category_column",
    "title": "Chart Title"
}}

**Table:**
{{
    "columns": ["col1", "col2", "col3"],
    "title": "Table Title"
}}

**Filter:**
{{
    "column": "filter_column"
}}

**Pivot:**
{{
    "row_columns": ["dim1"],
    "column_columns": ["dim2"],
    "value_column": "measure_column",
    "aggregation": "COUNT|SUM|AVG|MAX|MIN|NONE",
    "title": "Pivot Title"
}}
NOTE: For metric view measures, use "NONE" as aggregation - this applies MEASURE() function.

## IMPORTANT GUIDELINES

1. Preserve the dashboard's existing theme/styling (uiSettings) - only modify widgets
2. Use the existing dataset(s) when adding new widgets
3. Position new widgets to fit with existing layout (avoid overlaps)
4. When removing widgets, consider layout adjustments for remaining widgets
5. Keep widget titles clear and descriptive
6. The dashboard grid is 6 columns wide, widgets should fit within this grid

## METRIC VIEW RULES

If the dataset is a "Metric View" (indicated in Datasets section above):
- Measure columns are PRE-AGGREGATED - they already contain aggregated values
- For measure columns, ALWAYS use `"aggregation": "NONE"` - this applies MEASURE() function
- NEVER use SUM/AVG/COUNT on measure columns - this would double-aggregate and cause errors
- Dimension columns (non-measures) can be used for grouping, filtering, and COUNT aggregations
- Look at existing widgets to identify which columns use MEASURE() - those are measure columns

## CALCULATED COLUMNS

If a widget needs a column that doesn't exist, you can CREATE a calculated column using SQL expressions.
This is useful for:
- Time differences (SLA metrics, duration calculations)
- Mathematical transformations
- Conditional logic
- String manipulations

**Use calculated_columns when:**
- The user asks for a metric that requires computation (e.g., "average response time", "time to resolution")
- You need to derive a value from existing columns
- The column they need doesn't exist but can be computed

**Supported SQL functions in expressions:**
- `timediff(unit, start_timestamp, end_timestamp)` - Time difference (MINUTE, HOUR, DAY, MONTH, YEAR)
- `datediff(unit, start_date, end_date)` - Date difference
- Basic math: `+`, `-`, `*`, `/`
- `CASE WHEN ... THEN ... ELSE ... END`
- `COALESCE(col1, col2)`
- `CONCAT(str1, str2)`

**Example columns (add to the "columns" array in your response):**
```json
{{
    "displayName": "resolution_time_minutes",
    "expression": "timediff(MINUTE, created_time, resolution_time)",
    "description": "Time from ticket creation to resolution in minutes"
}}
{{
    "displayName": "is_sla_breached",
    "expression": "CASE WHEN timediff(MINUTE, created_time, first_response_time) > expected_sla THEN 1 ELSE 0 END",
    "description": "Whether SLA was breached (1=yes, 0=no)"
}}
```

**IMPORTANT:** After creating a column, you can reference it by displayName in widget configurations (value_column, x_column, etc.)"""


def _extract_json_from_response(response_text: str) -> Optional[Dict[str, Any]]:
    """
    Extract JSON from LLM response, handling markdown code blocks.
    
    Args:
        response_text: Raw response from LLM
        
    Returns:
        Parsed JSON dict or None if parsing fails
    """
    if not response_text:
        return None
    
    # Try direct parsing first
    try:
        return json.loads(response_text)
    except json.JSONDecodeError:
        pass
    
    # Try to extract JSON from markdown code blocks
    # Match ```json ... ``` or ``` ... ```
    code_block_pattern = r'```(?:json)?\s*([\s\S]*?)```'
    matches = re.findall(code_block_pattern, response_text)
    
    for match in matches:
        try:
            return json.loads(match.strip())
        except json.JSONDecodeError:
            continue
    
    # Try to find JSON object directly in the text
    # Look for { ... } pattern
    try:
        start_idx = response_text.find('{')
        if start_idx >= 0:
            # Find matching closing brace
            brace_count = 0
            for i, char in enumerate(response_text[start_idx:], start=start_idx):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        json_str = response_text[start_idx:i+1]
                        return json.loads(json_str)
    except json.JSONDecodeError:
        pass
    
    return None


def analyze_modification_request(
    prompt: str,
    dashboard_config: Dict[str, Any],
    llm_client: Any,
    columns_metadata: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[Dict[str, Any], str]:
    """
    Analyze a modification request using LLM.
    
    Args:
        prompt: User's modification request
        dashboard_config: Current dashboard configuration
        llm_client: OpenAI-compatible LLM client
        columns_metadata: Optional list of column info dicts with 'name', 'type', 'comment', 'is_measure'
        
    Returns:
        Tuple of (modification_plan, reasoning_text)
    """
    logger.info(f"Analyzing modification request: {prompt[:100]}...")
    
    # Extract current state
    current_widgets = _extract_current_widgets(dashboard_config)
    datasets = _extract_datasets(dashboard_config)
    
    logger.info(f"Found {len(current_widgets)} widgets and {len(datasets)} datasets in current dashboard")
    
    # Log columns metadata info
    if columns_metadata:
        logger.info(f"Using columns metadata with {len(columns_metadata)} columns")
    else:
        logger.info("No columns metadata provided - LLM will have limited column type information")
    
    # Build system prompt
    system_prompt = _build_modification_system_prompt(
        current_widgets=current_widgets,
        datasets=datasets,
        columns_metadata=columns_metadata,
    )
    
    try:
        logger.info("Calling LLM for modification analysis...")
        response = llm_client.chat.completions.create(
            model="databricks-claude-sonnet-4",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            max_tokens=2000,
        )
        
        # Validate response structure
        if not response:
            logger.error("LLM returned None response")
            return {
                "error": "LLM returned empty response. The model may not be available.",
                "reasoning": "Error: No response from AI model."
            }, "Error: No response from AI model"
        
        if not response.choices:
            logger.error(f"LLM response has no choices: {response}")
            return {
                "error": "LLM response has no choices. The model may have failed.",
                "reasoning": "Error: AI model returned invalid response."
            }, "Error: AI model returned invalid response"
        
        response_text = response.choices[0].message.content
        
        # Check if response content is empty
        if not response_text:
            logger.error(f"LLM response content is empty. Full response: {response}")
            return {
                "error": "LLM returned empty content. Check if the model 'databricks-claude-sonnet-4' is available in your workspace.",
                "reasoning": "Error: AI model returned empty response."
            }, "Error: AI model returned empty response"
        
        logger.info(f"Received LLM response ({len(response_text)} chars)")
        logger.debug(f"LLM response: {response_text[:500]}...")
        
        # Parse JSON from response (with fallback extraction)
        modification_plan = _extract_json_from_response(response_text)
        
        if modification_plan is None:
            logger.error(f"Failed to parse JSON from LLM response: {response_text[:500]}...")
            return {
                "error": f"Failed to parse LLM response as JSON. Response started with: {response_text[:200]}...",
                "reasoning": "Error: AI response was not valid JSON."
            }, "Error: Could not parse AI response as JSON"
        
        reasoning = modification_plan.get("reasoning", "Modification plan generated.")
        logger.info(f"Successfully parsed modification plan with {len(modification_plan.get('modifications', {}))} modification types")
        
        return modification_plan, reasoning
        
    except json.JSONDecodeError as e:
        logger.error(f"JSON decode error: {str(e)}")
        return {
            "error": f"Failed to parse LLM response: {str(e)}",
            "reasoning": "Error occurred while analyzing modification request."
        }, "Error: Could not parse AI response"
    except Exception as e:
        logger.error(f"LLM call failed with exception: {type(e).__name__}: {str(e)}")
        return {
            "error": f"LLM call failed: {type(e).__name__}: {str(e)}",
            "reasoning": "Error occurred while analyzing modification request."
        }, f"Error: {str(e)}"


def refine_modification_request(
    original_prompt: str,
    feedback: str,
    previous_plan: Dict[str, Any],
    dashboard_config: Dict[str, Any],
    llm_client: Any,
    columns_metadata: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[Dict[str, Any], str]:
    """
    Refine a modification plan based on user feedback.
    
    Args:
        original_prompt: Original modification request
        feedback: User's feedback on the plan
        previous_plan: Previous modification plan
        dashboard_config: Current dashboard configuration
        llm_client: OpenAI-compatible LLM client
        columns_metadata: Optional list of column info dicts with 'name', 'type', 'comment', 'is_measure'
        
    Returns:
        Tuple of (refined_modification_plan, reasoning_text)
    """
    logger.info(f"Refining modification request with feedback: {feedback[:100]}...")
    
    # Extract current state
    current_widgets = _extract_current_widgets(dashboard_config)
    datasets = _extract_datasets(dashboard_config)
    
    # Build refinement prompt with columns metadata
    system_prompt = _build_modification_system_prompt(
        current_widgets=current_widgets,
        datasets=datasets,
        columns_metadata=columns_metadata,
    )
    
    # Add context about previous plan
    previous_reasoning = previous_plan.get("reasoning", "")
    previous_summary = previous_plan.get("summary", "")
    
    refinement_context = f"""## PREVIOUS PLAN

**Previous Reasoning:** {previous_reasoning}

**Previous Summary:** {previous_summary}

## USER FEEDBACK

The user has provided feedback on the previous plan. Please update your modification plan accordingly.

Original request: "{original_prompt}"
User feedback: "{feedback}"

Generate an updated modification plan that addresses the user's feedback."""

    try:
        logger.info("Calling LLM for modification refinement...")
        response = llm_client.chat.completions.create(
            model="databricks-claude-sonnet-4",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": refinement_context}
            ],
            max_tokens=2000,
        )
        
        # Validate response structure
        if not response:
            logger.error("LLM returned None response during refinement")
            return {
                "error": "LLM returned empty response. The model may not be available.",
                "reasoning": "Error: No response from AI model."
            }, "Error: No response from AI model"
        
        if not response.choices:
            logger.error(f"LLM response has no choices during refinement: {response}")
            return {
                "error": "LLM response has no choices. The model may have failed.",
                "reasoning": "Error: AI model returned invalid response."
            }, "Error: AI model returned invalid response"
        
        response_text = response.choices[0].message.content
        
        # Check if response content is empty
        if not response_text:
            logger.error(f"LLM response content is empty during refinement. Full response: {response}")
            return {
                "error": "LLM returned empty content. Check if the model 'databricks-claude-sonnet-4' is available in your workspace.",
                "reasoning": "Error: AI model returned empty response."
            }, "Error: AI model returned empty response"
        
        logger.info(f"Received LLM refinement response ({len(response_text)} chars)")
        
        # Parse JSON from response (with fallback extraction)
        modification_plan = _extract_json_from_response(response_text)
        
        if modification_plan is None:
            logger.error(f"Failed to parse JSON from LLM refinement response: {response_text[:500]}...")
            return {
                "error": f"Failed to parse LLM response as JSON. Response started with: {response_text[:200]}...",
                "reasoning": "Error: AI response was not valid JSON."
            }, "Error: Could not parse AI response as JSON"
        
        reasoning = modification_plan.get("reasoning", "Refined modification plan generated.")
        logger.info("Successfully parsed refined modification plan")
        
        return modification_plan, reasoning
        
    except json.JSONDecodeError as e:
        logger.error(f"JSON decode error during refinement: {str(e)}")
        return {
            "error": f"Failed to parse LLM response: {str(e)}",
            "reasoning": "Error occurred while refining modification request."
        }, "Error: Could not parse AI response"
    except Exception as e:
        logger.error(f"LLM call failed during refinement with exception: {type(e).__name__}: {str(e)}")
        return {
            "error": f"LLM call failed: {type(e).__name__}: {str(e)}",
            "reasoning": "Error occurred while refining modification request."
        }, f"Error: {str(e)}"


def _create_widget_from_config(
    widget_type: str,
    config: Dict[str, Any],
    dataset_name: str,
) -> Optional[Dict[str, Any]]:
    """
    Create a widget from configuration.
    
    Args:
        widget_type: Type of widget (counter, bar_chart, line_chart, etc.)
        config: Widget-specific configuration
        dataset_name: Dataset name to use
        
    Returns:
        Widget configuration dict or None if type not recognized
    """
    widget_type = widget_type.lower()
    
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
    elif widget_type == "table":
        columns = config.get("columns", [])
        return create_table_widget(
            title=config.get("title", "Data Table"),
            visible_columns=columns,
            dataset_name=dataset_name,
            all_columns=columns,
        )
    elif widget_type == "text":
        return create_text_widget(
            title=config.get("title", ""),
            content=config.get("content", ""),
        )
    
    return None


def apply_modifications(
    dashboard_config: Dict[str, Any],
    modification_plan: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Apply a modification plan to a dashboard configuration.
    
    Args:
        dashboard_config: Current dashboard configuration
        modification_plan: The modification plan from LLM
        
    Returns:
        Updated dashboard configuration
    """
    logger.info("Starting apply_modifications...")
    logger.info(f"Modification plan keys: {list(modification_plan.keys())}")
    
    # Deep copy the config to avoid mutations
    updated_config = json.loads(json.dumps(dashboard_config))
    
    modifications = modification_plan.get("modifications", {})
    layout_adjustments = modification_plan.get("layout_adjustments", {})
    
    # Log what we're about to apply
    add_list = modifications.get("add", [])
    remove_list = modifications.get("remove", [])
    modify_list = modifications.get("modify", [])
    reposition_list = layout_adjustments.get("reposition", [])
    
    logger.info(f"Modifications to apply: add={len(add_list)}, remove={len(remove_list)}, modify={len(modify_list)}, reposition={len(reposition_list)}")
    
    if add_list:
        logger.info(f"Widgets to ADD: {[item.get('widget_type', 'unknown') + ': ' + str(item.get('config', {}).get('title', 'untitled')) for item in add_list]}")
    if remove_list:
        logger.info(f"Widgets to REMOVE: {[item.get('widget_name', item.get('title', 'unknown')) for item in remove_list]}")
    if modify_list:
        logger.info(f"Widgets to MODIFY: {[item.get('widget_name', item.get('current_title', 'unknown')) for item in modify_list]}")
    
    # Get the first page's layout (most dashboards have one page)
    pages = updated_config.get("pages", [])
    if not pages:
        return updated_config
    
    page = pages[0]
    layout = page.get("layout", [])
    
    # Get dataset info for creating widgets
    datasets = updated_config.get("datasets", [])
    default_dataset_name = datasets[0].get("name") if datasets else "default"
    
    # Step 0: Add custom expression columns to the first dataset
    new_columns = modification_plan.get("columns", [])
    if new_columns and datasets:
        logger.info(f"Adding {len(new_columns)} custom expression columns to dataset")
        
        # Get or create the columns array in the first dataset
        if "columns" not in datasets[0]:
            datasets[0]["columns"] = []
        
        existing_col_names = {col.get("displayName", "") for col in datasets[0]["columns"]}
        
        for new_col in new_columns:
            col_name = new_col.get("displayName", "")
            col_expression = new_col.get("expression", "")
            col_description = new_col.get("description", "")
            
            if not col_name or not col_expression:
                logger.warning(f"Skipping column with missing displayName or expression: {new_col}")
                continue
            
            # Skip if column already exists
            if col_name in existing_col_names:
                logger.info(f"Column '{col_name}' already exists, skipping")
                continue
            
            # Add the custom expression column
            datasets[0]["columns"].append({
                "displayName": col_name,
                "description": col_description,
                "expression": col_expression
            })
            existing_col_names.add(col_name)
            logger.info(f"Added column: {col_name} = {col_expression}")
    
    # Log existing widgets for debugging (name and title)
    existing_widgets_info = [
        f"{item.get('widget', {}).get('name', 'unknown')}: '{item.get('widget', {}).get('spec', {}).get('frame', {}).get('title', '')}'"
        for item in layout
    ]
    logger.info(f"Existing widgets in dashboard: {existing_widgets_info}")
    
    # Helper function to find widget by name, title, or position
    def find_widget_index(target_name: str = None, target_title: str = None, target_position: dict = None) -> int:
        """Find widget index by name (preferred), title, or position. Returns -1 if not found."""
        for idx, item in enumerate(layout):
            widget = item.get("widget", {})
            widget_name = widget.get("name", "")
            spec = widget.get("spec", {})
            title = spec.get("frame", {}).get("title", "")
            position = item.get("position", {})
            
            # Match by widget_name (most reliable)
            if target_name and widget_name == target_name:
                return idx
            
            # Match by title (case-insensitive)
            if target_title and title.lower() == target_title.lower():
                return idx
            
            # Match by position
            if target_position:
                if (position.get("x") == target_position.get("x") and 
                    position.get("y") == target_position.get("y")):
                    return idx
        
        return -1
    
    # Step 1: Remove widgets
    widgets_removed = 0
    for remove_item in remove_list:
        target_name = remove_item.get("widget_name")
        target_title = remove_item.get("title")
        
        idx = find_widget_index(target_name=target_name, target_title=target_title)
        if idx >= 0:
            removed_widget = layout.pop(idx)
            removed_name = removed_widget.get("widget", {}).get("name", "unknown")
            logger.info(f"Removed widget: {removed_name}")
            widgets_removed += 1
        else:
            logger.warning(f"Could not find widget to remove: name={target_name}, title={target_title}")
    
    if widgets_removed > 0:
        logger.info(f"Total widgets removed: {widgets_removed}")
    
    # Step 2: Modify existing widgets (remove old, add new with same/updated position)
    widgets_modified = 0
    for mod in modify_list:
        target_name = mod.get("widget_name")
        target_title = mod.get("current_title")
        new_widget_type = mod.get("widget_type", "").lower()
        new_config = mod.get("new_config", {})
        new_position = mod.get("position")
        
        # Find the widget to modify
        idx = find_widget_index(target_name=target_name, target_title=target_title)
        
        if idx < 0:
            logger.warning(f"Could not find widget to modify: name={target_name}, title={target_title}")
            continue
        
        # Get original position if not specified
        original_item = layout[idx]
        original_position = original_item.get("position", {"x": 0, "y": 0, "width": 3, "height": 4})
        final_position = new_position if new_position else original_position
        
        # Create the new widget based on type and config
        new_widget = _create_widget_from_config(
            widget_type=new_widget_type,
            config=new_config,
            dataset_name=default_dataset_name,
        )
        
        if new_widget:
            # Replace the old widget with the new one
            layout[idx] = {
                "widget": new_widget,
                "position": final_position,
            }
            logger.info(f"Modified widget at index {idx}: {target_name or target_title} -> {new_widget_type}")
            widgets_modified += 1
        else:
            logger.warning(f"Failed to create replacement widget for: {target_name or target_title}, type={new_widget_type}")
    
    if widgets_modified > 0:
        logger.info(f"Total widgets modified: {widgets_modified}")
    
    # Step 3: Add new widgets
    widgets_added = 0
    for add_item in add_list:
        widget_type = add_item.get("widget_type", "").lower()
        config = add_item.get("config", {})
        position = add_item.get("position", {"x": 0, "y": 0, "width": 3, "height": 4})
        
        new_widget = _create_widget_from_config(
            widget_type=widget_type,
            config=config,
            dataset_name=default_dataset_name,
        )
        
        if new_widget:
            layout.append({
                "widget": new_widget,
                "position": position,
            })
            widgets_added += 1
            logger.info(f"Added widget: {widget_type} - '{config.get('title', 'untitled')}' at position {position}")
        else:
            logger.warning(f"Failed to create widget for type: {widget_type}, config: {config}")
    
    logger.info(f"Total widgets added: {widgets_added}")
    
    # Step 4: Apply layout adjustments
    for repos in reposition_list:
        title = repos.get("title", "").lower()
        new_position = repos.get("new_position", {})
        
        for item in layout:
            widget = item.get("widget", {})
            spec = widget.get("spec", {})
            frame = spec.get("frame", {})
            
            if frame.get("title", "").lower() == title:
                item["position"].update(new_position)
                break
    
    # Update the page layout
    page["layout"] = layout
    
    logger.info(f"apply_modifications complete. Final layout has {len(layout)} widgets")
    
    return updated_config
