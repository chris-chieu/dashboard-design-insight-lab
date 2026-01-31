"""
State Schema for LangGraph Dashboard Modification

Defines the TypedDict state that flows through the graph nodes.
"""

from typing import TypedDict, List, Dict, Any, Optional, Literal


class ContextEntry(TypedDict):
    """Single entry in the context trace."""
    step: str
    source: Literal["system", "llm", "user"]
    content: str
    timestamp: str


class ModificationState(TypedDict):
    """State passed between nodes in the LangGraph state machine."""
    
    # Input
    user_prompt: str
    dashboard_config: Dict[str, Any]
    
    # Context trace (accumulates through flow)
    context_trace: List[ContextEntry]
    
    # Fetched data
    columns_metadata: List[Dict[str, Any]]
    existing_widgets: Optional[List[Dict[str, Any]]]
    dataset_name: Optional[str]
    
    # Intent classification
    intent: Optional[Literal["add", "remove", "modify", "improve"]]
    audience: Optional[str]
    
    # Proposals (before confirmation)
    proposed_changes: List[Dict[str, Any]]
    reasoning: str
    
    # Confirmed changes (populated after user confirmation)
    widgets_to_add: List[Dict]
    widgets_to_remove: List[Dict]
    widgets_to_modify: List[Dict]
    calculated_columns: List[Dict]
    layout_plan: Optional[Dict]
    
    # Flow control
    awaiting_confirmation: bool
    user_confirmed: bool
    user_feedback: Optional[str]
