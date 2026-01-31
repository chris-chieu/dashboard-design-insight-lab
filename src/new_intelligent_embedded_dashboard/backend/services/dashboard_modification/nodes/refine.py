"""
Refine Node

Handles user feedback and prepares state for re-proposal.
"""

from typing import Dict, Any

from ..schemas.state_schema import ModificationState
from ..state import add_to_context


def refine_node(state: ModificationState) -> ModificationState:
    """
    Process user feedback and prepare for re-proposal.
    
    This node adds user feedback to the context trace and clears
    previous proposals so the next proposal node can generate new ones.
    
    Args:
        state: Current graph state with user_feedback set
        
    Returns:
        Updated state ready for re-classification/re-proposal
    """
    user_feedback = state.get("user_feedback", "")
    
    # Add user feedback to context
    if user_feedback:
        state = add_to_context(state, "user_refine", "user", f"Feedback: {user_feedback}")
    
    # Clear previous proposals and reset confirmation state
    return {
        **state,
        "proposed_changes": [],
        "reasoning": "",
        "awaiting_confirmation": False,
        "user_confirmed": False,
        "user_feedback": None,  # Clear after processing
    }
