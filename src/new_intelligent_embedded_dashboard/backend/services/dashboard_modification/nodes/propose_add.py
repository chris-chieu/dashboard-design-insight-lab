"""
Propose Add Node

Analyzes user request and proposes widget additions.
"""

import json
import re
from typing import Dict, Any, List, Optional

from langchain_core.runnables import RunnableConfig

from ..schemas.state_schema import ModificationState
from ..state import add_to_context, format_context_for_llm
from ..validators.column_validator import ColumnValidator
from ..prompts.system_prompt import WIDGET_PROPOSAL_PROMPT


def _format_columns_for_prompt(columns: List[Dict[str, Any]]) -> str:
    """Format columns for LLM prompt with clear organization."""
    if not columns:
        return "⚠️ No columns available"

    # Separate measures and dimensions
    measures = [col for col in columns if col.get("is_measure", False)]
    dimensions = [col for col in columns if not col.get("is_measure", False)]

    lines = []

    # Header with count
    lines.append(f"Total: {len(columns)} columns ({len(measures)} measures, {len(dimensions)} dimensions)")
    lines.append("")

    # Measures first (more important for metrics)
    if measures:
        lines.append("🔢 MEASURES (Pre-aggregated - use aggregation=NONE):")
        for col in measures:
            comment = col.get("comment", "")
            if comment and comment != "No description available":
                lines.append(f"  ✓ {col['name']} ({col.get('type', 'unknown')}): {comment}")
            else:
                lines.append(f"  ✓ {col['name']} ({col.get('type', 'unknown')})")
        lines.append("")

    # Dimensions
    if dimensions:
        lines.append("📊 DIMENSIONS (For grouping/aggregating):")
        for col in dimensions:
            comment = col.get("comment", "")
            col_type = col.get('type', 'unknown')
            if comment and comment != "No description available":
                lines.append(f"  ✓ {col['name']} ({col_type}): {comment}")
            else:
                lines.append(f"  ✓ {col['name']} ({col_type})")

    return "\n".join(lines)


def _format_widgets_for_prompt(widgets: List[Dict[str, Any]]) -> str:
    """Format existing widgets for LLM prompt."""
    lines = []
    for w in widgets:
        if w.get("is_spacer"):
            continue
        lines.append(f"- [{w.get('widget_name')}] {w.get('widget_type', 'unknown').upper()}: {w.get('title', '(no title)')}")
    return "\n".join(lines) if lines else "No widgets on dashboard"


def _extract_widget_proposal(response_text: str) -> Optional[Dict[str, Any]]:
    """Extract widget proposal from LLM response."""
    if not response_text:
        return None
    
    # Try to find JSON
    try:
        start_idx = response_text.find('{')
        if start_idx >= 0:
            brace_count = 0
            for i, char in enumerate(response_text[start_idx:], start=start_idx):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        return json.loads(response_text[start_idx:i+1])
    except json.JSONDecodeError:
        pass
    
    # Try code block extraction
    code_block_pattern = r'```(?:json)?\s*([\s\S]*?)```'
    matches = re.findall(code_block_pattern, response_text)
    for match in matches:
        try:
            return json.loads(match.strip())
        except json.JSONDecodeError:
            continue
    
    return None


def _infer_widget_from_prompt(
    user_prompt: str,
    columns: List[Dict[str, Any]],
    validator: ColumnValidator,
) -> Dict[str, Any]:
    """
    Infer widget configuration from user prompt using simple heuristics.
    """
    prompt_lower = user_prompt.lower()
    
    # Get column lists
    measure_cols = validator.get_measure_columns()
    dimension_cols = validator.get_dimension_columns()
    timestamp_cols = validator.get_timestamp_columns()
    
    # Detect widget type from keywords
    widget_type = "counter"  # Default
    
    if any(kw in prompt_lower for kw in ["counter", "total", "count", "sum", "average", "kpi"]):
        widget_type = "counter"
    elif any(kw in prompt_lower for kw in ["bar chart", "bar", "horizontal"]):
        widget_type = "bar_chart"
    elif any(kw in prompt_lower for kw in ["line chart", "line", "trend", "over time"]):
        widget_type = "line_chart"
    elif any(kw in prompt_lower for kw in ["pie chart", "pie", "distribution", "breakdown"]):
        widget_type = "pie_chart"
    elif any(kw in prompt_lower for kw in ["table", "list", "details"]):
        widget_type = "table"
    elif any(kw in prompt_lower for kw in ["filter"]):
        widget_type = "filter"
    elif any(kw in prompt_lower for kw in ["pivot"]):
        widget_type = "pivot"
    
    # Find mentioned column
    mentioned_col = None
    for col in columns:
        if col["name"].lower() in prompt_lower or col["name"].replace("_", " ").lower() in prompt_lower:
            mentioned_col = col
            break
    
    # Build config based on widget type
    if widget_type == "counter":
        value_col = mentioned_col["name"] if mentioned_col else (measure_cols[0] if measure_cols else dimension_cols[0] if dimension_cols else "id")
        is_measure = mentioned_col.get("is_measure", False) if mentioned_col else (value_col in measure_cols)
        return {
            "action": "add",
            "widget_type": "counter",
            "config": {
                "value_column": value_col,
                "aggregation": "NONE" if is_measure else "COUNT",
                "title": f"Total {value_col.replace('_', ' ').title()}",
            },
            "reason": f"Adding counter for {value_col}",
        }
    
    elif widget_type == "bar_chart":
        y_col = mentioned_col["name"] if mentioned_col and not mentioned_col.get("is_measure") else (dimension_cols[0] if dimension_cols else "category")
        x_col = measure_cols[0] if measure_cols else y_col
        return {
            "action": "add",
            "widget_type": "bar_chart",
            "config": {
                "x_column": x_col,
                "y_column": y_col,
                "aggregation": "NONE" if x_col in measure_cols else "COUNT",
                "title": f"{y_col.replace('_', ' ').title()} by {x_col.replace('_', ' ').title()}",
            },
            "reason": f"Adding bar chart showing {y_col} by {x_col}",
        }
    
    elif widget_type == "line_chart":
        x_col = timestamp_cols[0]["name"] if timestamp_cols else (dimension_cols[0] if dimension_cols else "date")
        y_col = mentioned_col["name"] if mentioned_col and mentioned_col.get("is_measure") else (measure_cols[0] if measure_cols else "value")
        return {
            "action": "add",
            "widget_type": "line_chart",
            "config": {
                "x_column": x_col,
                "y_column": y_col,
                "aggregation": "NONE" if y_col in measure_cols else "COUNT",
                "time_granularity": "MONTH",
                "title": f"{y_col.replace('_', ' ').title()} Trend",
            },
            "reason": f"Adding line chart showing {y_col} trend over {x_col}",
        }
    
    elif widget_type == "pie_chart":
        cat_col = mentioned_col["name"] if mentioned_col and not mentioned_col.get("is_measure") else (dimension_cols[0] if dimension_cols else "category")
        return {
            "action": "add",
            "widget_type": "pie_chart",
            "config": {
                "value_column": cat_col,
                "category_column": cat_col,
                "aggregation": "COUNT",
                "title": f"Distribution by {cat_col.replace('_', ' ').title()}",
            },
            "reason": f"Adding pie chart showing distribution by {cat_col}",
        }
    
    elif widget_type == "table":
        table_cols = [col["name"] for col in dimension_cols[:5]] if dimension_cols else [columns[0]["name"]] if columns else ["id"]
        return {
            "action": "add",
            "widget_type": "table",
            "config": {
                "columns": table_cols,
                "title": "Data Table",
            },
            "reason": f"Adding table with {len(table_cols)} columns",
        }
    
    elif widget_type == "filter":
        filter_col = mentioned_col["name"] if mentioned_col else (dimension_cols[0] if dimension_cols else "status")
        return {
            "action": "add",
            "widget_type": "filter",
            "config": {
                "column": filter_col,
            },
            "reason": f"Adding filter for {filter_col}",
        }
    
    elif widget_type == "pivot":
        row_cols = [dimension_cols[0]] if dimension_cols else ["category"]
        value_col = measure_cols[0] if measure_cols else (dimension_cols[0] if dimension_cols else "value")
        return {
            "action": "add",
            "widget_type": "pivot",
            "config": {
                "row_columns": row_cols,
                "value_column": value_col,
                "aggregation": "NONE" if value_col in measure_cols else "COUNT",
                "title": f"Pivot by {row_cols[0].replace('_', ' ').title()}",
            },
            "reason": f"Adding pivot table for {value_col} by {row_cols[0]}",
        }
    
    # Default to counter
    return {
        "action": "add",
        "widget_type": "counter",
        "config": {
            "value_column": columns[0]["name"] if columns else "id",
            "aggregation": "COUNT",
            "title": "Count",
        },
        "reason": "Adding default counter",
    }


def propose_add_node(state: ModificationState, config: RunnableConfig) -> ModificationState:
    """
    Propose widget addition based on user request.
    
    The LLM is the primary decision maker following a 3-step process:
    1. IDENTIFY the column (or determine if it needs to be calculated)
    2. DETERMINE the aggregation (AVG, SUM, COUNT, etc.)
    3. DETERMINE the widget type
    
    Heuristic fallback is only used if LLM fails completely.
    
    Args:
        state: Current graph state
        config: LangGraph runnable config containing llm_client
        
    Returns:
        Updated state with proposed_changes and awaiting_confirmation
    """
    import logging
    logger = logging.getLogger(__name__)
    
    user_prompt = state.get("user_prompt", "")
    columns = state.get("columns_metadata", [])
    existing_widgets = state.get("existing_widgets", [])
    llm_client = config.get("configurable", {}).get("llm_client")
    context = format_context_for_llm(state.get("context_trace", []))
    
    validator = ColumnValidator(columns)
    
    proposal = None
    reasoning = ""
    used_fallback = False
    
    # Log available columns for debugging
    logger.info(f"propose_add_node: Processing request '{user_prompt[:100]}...'")
    logger.info(f"propose_add_node: {len(columns)} columns available")
    if columns:
        logger.debug(f"propose_add_node: Column names: {[c['name'] for c in columns[:20]]}")
    
    # Primary: LLM-based proposal
    if llm_client:
        try:
            formatted_columns = _format_columns_for_prompt(columns)
            formatted_widgets = _format_widgets_for_prompt(existing_widgets)
            
            prompt = WIDGET_PROPOSAL_PROMPT.format(
                columns_list=formatted_columns,
                widgets_list=formatted_widgets,
                user_prompt=user_prompt,
                context=context,
            )
            
            logger.debug(f"propose_add_node: Sending prompt to LLM with {len(columns)} columns")
            
            response = llm_client.chat.completions.create(
                model="databricks-claude-sonnet-4",
                messages=[
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1500,
            )
            
            if response and response.choices:
                response_text = response.choices[0].message.content
                logger.info(f"propose_add_node: Full LLM response:\n{response_text}")
                
                proposal = _extract_widget_proposal(response_text)
                logger.info(f"propose_add_node: Extracted proposal JSON: {json.dumps(proposal, indent=2) if proposal else 'None'}")
                if proposal:
                    reasoning = proposal.get("reason", "Widget proposed by AI")
                    
                    # Handle calculated column if present (check both key names)
                    col = proposal.get("column") or proposal.get("calculated_column")
                    if col:
                        logger.info(f"propose_add_node: LLM proposed calculated column: {col.get('displayName', col.get('display_name', 'unnamed'))}")
                        reasoning += f" (includes calculated column)"
                    
                    logger.info(f"propose_add_node: LLM proposal successful - {proposal.get('widget_type')} with {proposal.get('config', {}).get('aggregation', 'N/A')} aggregation")
                else:
                    logger.warning(f"propose_add_node: Could not parse JSON from LLM response")
        
        except Exception as e:
            logger.error(f"propose_add_node: LLM call failed: {str(e)}")
    else:
        logger.warning("propose_add_node: No LLM client available")
    
    # Fallback: Heuristic-based proposal (emergency only)
    if not proposal:
        logger.warning("propose_add_node: Using heuristic fallback (LLM failed or unavailable)")
        used_fallback = True
        proposal = _infer_widget_from_prompt(user_prompt, columns, validator)
        reasoning = proposal.get("reason", "Widget inferred from request")
        reasoning += " [FALLBACK: LLM unavailable]"
    
    # Validate column references (skip validation for calculated columns)
    widget_config = proposal.get("config", {})
    has_calculated_column = "column" in proposal or "calculated_column" in proposal
    
    if not has_calculated_column:
        validation = validator.validate_config(widget_config)
        
        if not validation.is_valid:
            # Add validation error to proposal
            proposal["validation_error"] = validation.error
            proposal["suggestions"] = validation.suggestions
            reasoning += f" (Warning: {validation.error})"
            logger.warning(f"propose_add_node: Validation warning: {validation.error}")
    
    # Build context message
    widget_type = proposal.get("widget_type", "unknown")
    title = widget_config.get("title", "")
    context_content = f"Proposing to add {widget_type}"
    if title:
        context_content += f": '{title}'"
    context_content += f". {reasoning}"
    
    if used_fallback:
        context_content += " [Used heuristic fallback]"
    
    state = add_to_context(state, "propose_add", "llm", context_content)
    
    return {
        **state,
        "proposed_changes": [proposal],
        "reasoning": reasoning,
        "awaiting_confirmation": True,
    }
