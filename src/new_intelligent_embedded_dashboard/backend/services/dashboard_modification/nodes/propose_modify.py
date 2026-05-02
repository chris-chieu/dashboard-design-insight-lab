"""
Propose Modify Node

Analyzes user request and proposes widget modifications using LLM.
"""

import json
import re
from typing import Dict, Any, List, Optional, Tuple

from langchain_core.runnables import RunnableConfig

from ..schemas.state_schema import ModificationState
from ..state import add_to_context, format_context_for_llm
from ..validators.column_validator import ColumnValidator
from ..prompts.system_prompt import WIDGET_MODIFICATION_PROMPT


def _tokenize(text: str) -> set:
    """Extract meaningful words from text, ignoring common words."""
    # Remove punctuation and split into words
    words = re.findall(r'\b[a-z]+\b', text.lower())
    # Filter out very common words
    stop_words = {'the', 'a', 'an', 'to', 'for', 'of', 'and', 'or', 'in', 'on', 'at', 'is', 'it', 'my', 'this', 'that'}
    return {w for w in words if w not in stop_words and len(w) > 1}


def _calculate_title_match_score(title: str, prompt: str) -> float:
    """
    Calculate a match score between widget title and user prompt.
    Returns a score between 0 and 1, where 1 is a perfect match.
    """
    if not title:
        return 0.0
    
    title_words = _tokenize(title)
    prompt_words = _tokenize(prompt)
    
    if not title_words:
        return 0.0
    
    # Count how many title words appear in the prompt
    matching_words = title_words & prompt_words
    
    # Score is the proportion of title words found in prompt
    return len(matching_words) / len(title_words)


def _find_widget_to_modify(
    user_prompt: str,
    existing_widgets: List[Dict[str, Any]],
) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    Find the widget the user wants to modify using word-level matching.
    
    Returns:
        Tuple of (matched_widget, match_reason)
    """
    prompt_lower = user_prompt.lower()
    
    # Filter out spacers
    valid_widgets = [w for w in existing_widgets if not w.get("is_spacer")]
    
    if not valid_widgets:
        return None, "No widgets available to modify"
    
    # First pass: Score all widgets by title match
    scored_widgets = []
    for w in valid_widgets:
        title = w.get("title", "")
        score = _calculate_title_match_score(title, prompt_lower)
        scored_widgets.append((w, score, "title"))
    
    # Sort by score descending
    scored_widgets.sort(key=lambda x: x[1], reverse=True)
    
    # If we have a good title match (at least 50% of title words match), use it
    if scored_widgets and scored_widgets[0][1] >= 0.5:
        best_match = scored_widgets[0][0]
        match_score = scored_widgets[0][1]
        return best_match, f"Matched by title '{best_match.get('title')}' (score: {match_score:.0%})"
    
    # Second pass: Check for exact title substring match (case-insensitive)
    for w in valid_widgets:
        title = w.get("title", "").lower()
        if title and title in prompt_lower:
            return w, f"Matched by exact title '{w.get('title')}'"
    
    # Third pass: Check for widget type keywords
    type_keywords = {
        "counter": ["counter", "kpi", "metric", "number"],
        "bar_chart": ["bar chart", "bar", "horizontal chart"],
        "line_chart": ["line chart", "line", "trend", "time series"],
        "pie_chart": ["pie chart", "pie", "donut", "distribution"],
        "table": ["table", "grid", "list"],
        "filter": ["filter", "dropdown", "selector"],
        "pivot": ["pivot", "cross-tab", "crosstab"],
    }
    
    for w in valid_widgets:
        widget_type = w.get("widget_type", "").lower()
        keywords = type_keywords.get(widget_type, [])
        
        for kw in keywords:
            if kw in prompt_lower:
                return w, f"Matched by type keyword '{kw}' (widget: {w.get('title', w.get('widget_name'))})"
    
    # If still no match but there's only one widget, use it
    if len(valid_widgets) == 1:
        return valid_widgets[0], "Only one widget available, assuming it's the target"
    
    # No confident match found
    return None, "Could not identify which widget to modify"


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


def _format_widget_config(target_widget: Dict[str, Any]) -> str:
    """Format current widget configuration for LLM prompt."""
    lines = []
    
    # Add encodings info
    encodings = target_widget.get("encodings", {})
    if encodings:
        lines.append("Encodings:")
        for key, value in encodings.items():
            if isinstance(value, dict):
                field_name = value.get("fieldName", "unknown")
                agg = value.get("scale", {}).get("type", "")
                lines.append(f"  - {key}: {field_name}" + (f" ({agg})" if agg else ""))
            else:
                lines.append(f"  - {key}: {value}")
    
    # Add fields info
    fields = target_widget.get("fields", [])
    if fields:
        lines.append("Fields:")
        for field in fields[:5]:  # Limit to 5 fields
            if isinstance(field, dict):
                lines.append(f"  - {field.get('name', 'unknown')}")
            else:
                lines.append(f"  - {field}")
    
    return "\n".join(lines) if lines else "No detailed configuration available"


def _extract_json_from_response(response_text: str) -> Optional[Dict[str, Any]]:
    """Extract JSON from LLM response."""
    if not response_text:
        return None
    
    # Try direct parsing
    try:
        return json.loads(response_text)
    except json.JSONDecodeError:
        pass
    
    # Try to extract from code blocks
    code_block_pattern = r'```(?:json)?\s*([\s\S]*?)```'
    matches = re.findall(code_block_pattern, response_text)
    for match in matches:
        try:
            return json.loads(match.strip())
        except json.JSONDecodeError:
            continue
    
    # Try to find JSON object directly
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
    
    return None


def _infer_modification_fallback(
    user_prompt: str,
    target_widget: Dict[str, Any],
    columns: List[Dict[str, Any]],
    validator: ColumnValidator,
) -> Dict[str, Any]:
    """
    Fallback: Infer the modification from user prompt using rules.
    Used when LLM is not available or fails.
    """
    prompt_lower = user_prompt.lower()
    widget_type = target_widget.get("widget_type", "counter")
    
    # Start with existing config
    new_config = {}
    
    # Check for column change
    mentioned_col = None
    for col in columns:
        col_name = col["name"].lower()
        if col_name in prompt_lower or col_name.replace("_", " ") in prompt_lower:
            mentioned_col = col
            break
    
    # Check for title change
    if "title" in prompt_lower or "rename" in prompt_lower or "name" in prompt_lower:
        title_match = re.search(r'(?:to|as)\s+["\']?([^"\']+)["\']?', prompt_lower)
        if title_match:
            new_config["title"] = title_match.group(1).strip().title()
    
    # Check for widget type change
    new_type = widget_type
    type_keywords = {
        "counter": ["counter", "kpi"],
        "bar_chart": ["bar chart", "bar"],
        "line_chart": ["line chart", "line", "trend"],
        "pie_chart": ["pie chart", "pie"],
        "table": ["table"],
        "filter": ["filter", "dropdown", "selector"],
        "pivot": ["pivot", "cross-tab"],
    }
    
    for wtype, keywords in type_keywords.items():
        if any(f"to {kw}" in prompt_lower or f"into {kw}" in prompt_lower for kw in keywords):
            new_type = wtype
            break
    
    # Build config based on widget type
    if new_type == "counter":
        if mentioned_col:
            new_config["value_column"] = mentioned_col["name"]
            new_config["aggregation"] = "NONE" if mentioned_col.get("is_measure") else "COUNT"
        else:
            encodings = target_widget.get("encodings", {})
            if "value" in encodings:
                new_config["value_column"] = encodings["value"].get("fieldName", "id")
            new_config["aggregation"] = "COUNT"
    
    elif new_type == "bar_chart":
        if mentioned_col:
            if mentioned_col.get("is_measure"):
                new_config["x_column"] = mentioned_col["name"]
                new_config["aggregation"] = "NONE"
            else:
                new_config["y_column"] = mentioned_col["name"]
                new_config["aggregation"] = "COUNT"
        if "y_column" not in new_config:
            dims = validator.get_dimension_columns()
            new_config["y_column"] = dims[0] if dims else "category"
        if "x_column" not in new_config:
            new_config["x_column"] = new_config["y_column"]
            new_config["aggregation"] = "COUNT"
    
    elif new_type == "pie_chart":
        if mentioned_col and not mentioned_col.get("is_measure"):
            new_config["category_column"] = mentioned_col["name"]
            new_config["value_column"] = mentioned_col["name"]
            new_config["aggregation"] = "COUNT"
        else:
            dims = validator.get_dimension_columns()
            new_config["category_column"] = dims[0] if dims else "category"
            new_config["value_column"] = new_config["category_column"]
            new_config["aggregation"] = "COUNT"
    
    elif new_type == "filter":
        # Filters use dimension columns
        if mentioned_col and not mentioned_col.get("is_measure"):
            new_config["column"] = mentioned_col["name"]
        else:
            # Use existing filter column or fall back to a dimension
            encodings = target_widget.get("encodings", {})
            fields = encodings.get("fields", [])
            if fields and isinstance(fields[0], dict):
                new_config["column"] = fields[0].get("fieldName", "status")
            else:
                dims = validator.get_dimension_columns()
                new_config["column"] = dims[0] if dims else "status"
    
    elif new_type == "pivot":
        if mentioned_col:
            if mentioned_col.get("is_measure"):
                new_config["value_column"] = mentioned_col["name"]
                new_config["aggregation"] = "NONE"
            else:
                new_config["row_columns"] = [mentioned_col["name"]]
                new_config["aggregation"] = "COUNT"
        else:
            dims = validator.get_dimension_columns()
            measures = validator.get_measure_columns()
            new_config["row_columns"] = [dims[0]] if dims else ["category"]
            new_config["value_column"] = measures[0] if measures else (dims[0] if dims else "value")
            new_config["aggregation"] = "NONE" if measures else "COUNT"
    
    # Add title if not set
    if "title" not in new_config:
        new_config["title"] = target_widget.get("title", "")
    
    return {
        "action": "modify",
        "widget_name": target_widget.get("widget_name"),
        "widget_type": new_type,
        "config": new_config,
        "position": target_widget.get("position"),
        "reason": f"Modifying '{target_widget.get('title', target_widget.get('widget_name'))}' (rule-based inference)",
    }


def propose_modify_node(state: ModificationState, config: RunnableConfig) -> ModificationState:
    """
    Propose widget modification based on user request using LLM.
    
    Args:
        state: Current graph state
        config: LangGraph runnable config containing llm_client
        
    Returns:
        Updated state with proposed_changes and awaiting_confirmation
    """
    user_prompt = state.get("user_prompt", "")
    columns = state.get("columns_metadata", [])
    existing_widgets = state.get("existing_widgets", [])
    llm_client = config.get("configurable", {}).get("llm_client")
    context = format_context_for_llm(state.get("context_trace", []))
    
    validator = ColumnValidator(columns)
    
    # Find widget to modify with improved matching
    target_widget, match_reason = _find_widget_to_modify(user_prompt, existing_widgets)
    
    if not target_widget:
        available = [
            f"{w.get('widget_type')}: {w.get('title', '(no title)')}"
            for w in existing_widgets if not w.get("is_spacer")
        ]
        
        reasoning = f"Could not identify widget to modify. {match_reason}. Available widgets: {', '.join(available)}"
        
        state = add_to_context(state, "propose_modify", "system", reasoning)
        
        return {
            **state,
            "proposed_changes": [{
                "action": "error",
                "error": "No matching widget found",
                "available_widgets": available,
                "match_reason": match_reason,
            }],
            "reasoning": reasoning,
            "awaiting_confirmation": True,
        }
    
    proposal = None
    reasoning = ""
    
    # Try LLM-based proposal
    if llm_client:
        try:
            prompt = WIDGET_MODIFICATION_PROMPT.format(
                widget_name=target_widget.get("widget_name", "unknown"),
                widget_type=target_widget.get("widget_type", "unknown"),
                widget_title=target_widget.get("title", "(no title)"),
                widget_config=_format_widget_config(target_widget),
                columns_list=_format_columns_for_prompt(columns),
                user_prompt=user_prompt,
                context=context,
            )
            
            response = llm_client.chat.completions.create(
                model="databricks-claude-sonnet-4",
                messages=[
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1000,
            )
            
            if response and response.choices:
                response_text = response.choices[0].message.content
                
                import logging
                logger = logging.getLogger(__name__)
                logger.info(f"propose_modify_node: Full LLM response:\n{response_text}")
                
                llm_result = _extract_json_from_response(response_text)
                logger.info(f"propose_modify_node: Extracted JSON: {json.dumps(llm_result, indent=2) if llm_result else 'None'}")
                
                if llm_result:
                    # Handle position changes - use LLM's position if provided, otherwise keep current
                    current_position = target_widget.get("position", {})
                    llm_position = llm_result.get("position")
                    
                    if llm_position:
                        # Merge LLM position with current (in case LLM only specifies some fields)
                        new_position = {
                            "x": llm_position.get("x", current_position.get("x", 0)),
                            "y": llm_position.get("y", current_position.get("y", 0)),
                            "width": llm_position.get("width", current_position.get("width", 3)),
                            "height": llm_position.get("height", current_position.get("height", 4)),
                        }
                        logger.info(f"propose_modify_node: Position change requested: {current_position} -> {new_position}")
                    else:
                        new_position = current_position
                    
                    proposal = {
                        "action": "modify",
                        "widget_name": target_widget.get("widget_name"),
                        "widget_type": llm_result.get("widget_type", target_widget.get("widget_type")),
                        "config": llm_result.get("config", {}),
                        "position": new_position,
                        "reason": llm_result.get("reason", "Modification proposed by AI"),
                    }
                    
                    # Handle calculated column if LLM proposed one
                    # Check both "column" and "calculated_column" keys (LLM may use either)
                    calculated_column = llm_result.get("column") or llm_result.get("calculated_column")
                    logger.info(f"propose_modify_node: Calculated column from LLM: {json.dumps(calculated_column, indent=2) if calculated_column else 'None'}")
                    
                    if calculated_column and calculated_column.get("expression"):
                        # Normalize the column object (handle both camelCase and snake_case)
                        display_name = calculated_column.get("displayName") or calculated_column.get("display_name", "calculated_column")
                        
                        proposal["column"] = {
                            "displayName": display_name,
                            "expression": calculated_column.get("expression"),
                            "description": calculated_column.get("description", ""),
                        }
                        logger.info(f"propose_modify_node: Added calculated column to proposal: {json.dumps(proposal['column'], indent=2)}")
                        
                        # IMPORTANT: Set the widget's value_column to use this calculated column
                        # This ensures the widget references the new column
                        if "config" not in proposal:
                            proposal["config"] = {}
                        proposal["config"]["value_column"] = display_name
                        logger.info(f"propose_modify_node: Set value_column to '{display_name}'")
                        
                    reasoning = llm_result.get("reason", "Modification proposed by AI")
        
        except Exception as e:
            # Log error and fall through to rule-based inference
            pass
    
    # Fallback to rule-based inference if LLM didn't produce a result
    if not proposal:
        proposal = _infer_modification_fallback(user_prompt, target_widget, columns, validator)
        reasoning = proposal.get("reason", "")
    
    # Validate column references (skip validation if using a calculated column)
    has_calculated_column = "column" in proposal or "calculated_column" in proposal
    if not has_calculated_column:
        validation = validator.validate_config(proposal.get("config", {}))
        if not validation.is_valid:
            proposal["validation_error"] = validation.error
            proposal["suggestions"] = validation.suggestions
            reasoning += f" (Warning: {validation.error})"
    
    # Track calculated columns in state
    calculated_columns = list(state.get("calculated_columns", []))
    if has_calculated_column:
        # Use whichever key is present
        col = proposal.get("column") or proposal.get("calculated_column")
        if col:
            calculated_columns.append(col)
    
    # Add match info to context
    context_content = f"{match_reason}. {reasoning}"
    state = add_to_context(state, "propose_modify", "llm", context_content)
    
    return {
        **state,
        "proposed_changes": [proposal],
        "reasoning": reasoning,
        "awaiting_confirmation": True,
        "calculated_columns": calculated_columns,
    }
