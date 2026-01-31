"""
State Helper Functions

Provides utilities for working with ModificationState, including context trace management.
"""

from datetime import datetime
from typing import Dict, Any, List, Literal

from .schemas.state_schema import ModificationState, ContextEntry


def add_to_context(
    state: ModificationState,
    step: str,
    source: Literal["system", "llm", "user"],
    content: str,
) -> ModificationState:
    """
    Add an entry to the context trace.
    
    Args:
        state: Current state
        step: Name of the step (e.g., "fetch_columns", "classify_intent")
        source: Who generated this content ("system", "llm", or "user")
        content: The content/reasoning to add
        
    Returns:
        Updated state with new context entry
    """
    entry: ContextEntry = {
        "step": step,
        "source": source,
        "content": content,
        "timestamp": datetime.utcnow().isoformat(),
    }
    
    existing_trace = state.get("context_trace", [])
    return {**state, "context_trace": existing_trace + [entry]}


def format_context_for_llm(context_trace: List[ContextEntry]) -> str:
    """
    Format the accumulated context as a string for LLM prompts.
    
    Args:
        context_trace: List of context entries
        
    Returns:
        Formatted string for inclusion in prompts
    """
    if not context_trace:
        return "No prior context."
    
    lines = ["## Conversation History\n"]
    
    source_labels = {
        "system": "[System]",
        "llm": "[Assistant]",
        "user": "[User]",
    }
    
    for entry in context_trace:
        label = source_labels.get(entry["source"], "[Unknown]")
        lines.append(f"{label} ({entry['step']}): {entry['content']}\n")
    
    return "\n".join(lines)


def create_initial_state(
    user_prompt: str,
    dashboard_config: Dict[str, Any],
) -> ModificationState:
    """
    Create the initial state for a new modification request.
    
    Args:
        user_prompt: The user's modification request
        dashboard_config: Current dashboard configuration
        
    Returns:
        Initial ModificationState
    """
    return ModificationState(
        user_prompt=user_prompt,
        dashboard_config=dashboard_config,
        context_trace=[{
            "step": "user_prompt",
            "source": "user",
            "content": user_prompt,
            "timestamp": datetime.utcnow().isoformat(),
        }],
        columns_metadata=[],
        existing_widgets=None,
        dataset_name=None,
        intent=None,
        audience=None,
        proposed_changes=[],
        reasoning="",
        widgets_to_add=[],
        widgets_to_remove=[],
        widgets_to_modify=[],
        calculated_columns=[],
        layout_plan=None,
        awaiting_confirmation=False,
        user_confirmed=False,
        user_feedback=None,
    )


def extract_widgets_from_config(dashboard_config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extract widget information from dashboard configuration.
    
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
            
            # Check for text widget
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


def extract_datasets_from_config(dashboard_config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract datasets from dashboard configuration."""
    return dashboard_config.get("datasets", [])


def get_dataset_name_from_config(dashboard_config: Dict[str, Any]) -> str:
    """Get the primary dataset name from dashboard configuration."""
    datasets = extract_datasets_from_config(dashboard_config)
    if datasets:
        return datasets[0].get("name", "default")
    return "default"
