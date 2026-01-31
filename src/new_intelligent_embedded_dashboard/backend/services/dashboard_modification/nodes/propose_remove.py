"""
Propose Remove Node

Analyzes user request and proposes widget removals.
"""

from typing import Dict, Any, List

from ..schemas.state_schema import ModificationState
from ..state import add_to_context


def _find_widgets_to_remove(
    user_prompt: str,
    existing_widgets: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Find widgets matching the user's removal request.
    """
    prompt_lower = user_prompt.lower()
    matches = []
    
    for w in existing_widgets:
        if w.get("is_spacer"):
            continue
        
        title = w.get("title", "").lower()
        widget_type = w.get("widget_type", "").lower()
        widget_name = w.get("widget_name", "").lower()
        
        # Check for matches
        matched = False
        
        # Check widget type mentions
        type_keywords = {
            "counter": ["counter", "kpi"],
            "bar_chart": ["bar chart", "bar", "horizontal chart"],
            "line_chart": ["line chart", "line", "trend chart"],
            "pie_chart": ["pie chart", "pie", "donut"],
            "table": ["table", "list"],
            "filter": ["filter"],
            "pivot": ["pivot", "pivot table"],
        }
        
        for wtype, keywords in type_keywords.items():
            if widget_type == wtype and any(kw in prompt_lower for kw in keywords):
                matched = True
                break
        
        # Check title mentions
        if title and title in prompt_lower:
            matched = True
        
        # Check for generic mentions like "duplicate" or specific words from title
        if not matched:
            title_words = title.split()
            for word in title_words:
                if len(word) > 3 and word in prompt_lower:
                    matched = True
                    break
        
        # Check for "duplicate" keyword - need more context
        if "duplicate" in prompt_lower and not matched:
            # Look for widgets with similar titles
            similar_titles = [
                other for other in existing_widgets
                if other.get("title", "").lower() == title and other != w
            ]
            if similar_titles:
                matched = True
        
        if matched:
            matches.append({
                "action": "remove",
                "widget_name": w.get("widget_name"),
                "widget_type": w.get("widget_type"),
                "title": w.get("title", "(no title)"),
                "position": w.get("position", {}),
                "reason": f"Removing {w.get('widget_type', 'widget')}: {w.get('title', w.get('widget_name'))}",
            })
    
    return matches


def propose_remove_node(state: ModificationState) -> ModificationState:
    """
    Propose widget removal based on user request.
    
    Args:
        state: Current graph state
        
    Returns:
        Updated state with proposed_changes and awaiting_confirmation
    """
    user_prompt = state.get("user_prompt", "")
    existing_widgets = state.get("existing_widgets", [])
    
    # Find widgets to remove
    matches = _find_widgets_to_remove(user_prompt, existing_widgets)
    
    if not matches:
        # No matches found - list available widgets
        available = [
            f"{w.get('widget_type')}: {w.get('title', '(no title)')} [{w.get('widget_name')}]"
            for w in existing_widgets if not w.get("is_spacer")
        ]
        
        reasoning = f"Could not identify widget to remove. Available widgets: {', '.join(available[:5])}"
        
        state = add_to_context(state, "propose_remove", "system", reasoning)
        
        return {
            **state,
            "proposed_changes": [{
                "action": "error",
                "error": "No matching widget found",
                "available_widgets": available,
                "reason": reasoning,
            }],
            "reasoning": reasoning,
            "awaiting_confirmation": True,
        }
    
    # Build reasoning
    if len(matches) == 1:
        reasoning = f"Found 1 widget to remove: {matches[0].get('title', matches[0].get('widget_name'))}"
    else:
        titles = [m.get("title", m.get("widget_name")) for m in matches]
        reasoning = f"Found {len(matches)} widgets to remove: {', '.join(titles)}"
    
    state = add_to_context(state, "propose_remove", "llm", reasoning)
    
    return {
        **state,
        "proposed_changes": matches,
        "reasoning": reasoning,
        "awaiting_confirmation": True,
    }
