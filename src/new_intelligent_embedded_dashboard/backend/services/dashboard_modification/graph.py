"""
LangGraph State Machine for Dashboard Modification

Defines the graph structure, routing logic, and main entry points.
"""

from typing import Dict, Any, Literal
from datetime import datetime

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from .schemas.state_schema import ModificationState
from .nodes import (
    fetch_columns_node,
    classify_intent_node,
    propose_add_node,
    propose_remove_node,
    propose_modify_agent_node,  # Using tool-calling agent instead of massive prompts
    propose_improve_node,
    execute_changes_node,
    plan_layout_node,
    refine_node,
)


# =============================================================================
# Routing Functions
# =============================================================================

def route_by_intent(state: ModificationState) -> str:
    """Route to appropriate propose node based on classified intent."""
    intent = state.get("intent", "add")
    
    if intent == "add":
        return "propose_add"
    elif intent == "remove":
        return "propose_remove"
    elif intent == "modify":
        return "propose_modify"
    elif intent == "improve":
        return "propose_improve"
    else:
        return "propose_add"  # Default


def route_refine_to_propose(state: ModificationState) -> str:
    """Route refinement back to appropriate propose node."""
    intent = state.get("intent", "add")
    
    if intent == "add":
        return "propose_add"
    elif intent == "remove":
        return "propose_remove"
    elif intent == "modify":
        return "propose_modify"
    elif intent == "improve":
        return "propose_improve"
    else:
        return "propose_add"


# =============================================================================
# Graph Definition
# =============================================================================

def build_modification_graph() -> StateGraph:
    """
    Build the LangGraph state machine for dashboard modifications.
    
    Flow:
    1. fetch_columns (always first)
    2. classify_intent
    3. propose_* (based on intent) -> END (pause for confirmation)
    4. [User confirms] -> execute_changes -> plan_layout -> END
    5. [User refines] -> refine -> propose_* (loop)
    """
    graph = StateGraph(ModificationState)
    
    # Add nodes
    graph.add_node("fetch_columns", fetch_columns_node)
    graph.add_node("classify_intent", classify_intent_node)
    graph.add_node("propose_add", propose_add_node)
    graph.add_node("propose_remove", propose_remove_node)
    graph.add_node("propose_modify", propose_modify_agent_node)  # Tool-calling agent
    graph.add_node("propose_improve", propose_improve_node)
    graph.add_node("execute_changes", execute_changes_node)
    graph.add_node("plan_layout", plan_layout_node)
    graph.add_node("refine", refine_node)
    
    # Entry point: always fetch columns first
    graph.set_entry_point("fetch_columns")
    
    # fetch_columns -> classify_intent
    graph.add_edge("fetch_columns", "classify_intent")
    
    # classify_intent -> propose_* (based on intent)
    graph.add_conditional_edges(
        "classify_intent",
        route_by_intent,
        {
            "propose_add": "propose_add",
            "propose_remove": "propose_remove",
            "propose_modify": "propose_modify",
            "propose_improve": "propose_improve",
        }
    )
    
    # All propose nodes END (pause for user confirmation)
    graph.add_edge("propose_add", END)
    graph.add_edge("propose_remove", END)
    graph.add_edge("propose_modify", END)
    graph.add_edge("propose_improve", END)
    
    # execute_changes -> plan_layout -> END
    graph.add_edge("execute_changes", "plan_layout")
    graph.add_edge("plan_layout", END)
    
    # refine -> propose_* (loop back based on intent)
    graph.add_conditional_edges(
        "refine",
        route_refine_to_propose,
        {
            "propose_add": "propose_add",
            "propose_remove": "propose_remove",
            "propose_modify": "propose_modify",
            "propose_improve": "propose_improve",
        }
    )
    
    return graph


# Create compiled graph with memory checkpointer
_graph = build_modification_graph()
_memory = MemorySaver()
modification_graph = _graph.compile(checkpointer=_memory)


# =============================================================================
# Public API Functions
# =============================================================================

def analyze_modification_request(
    prompt: str,
    dashboard_config: Dict[str, Any],
    llm_client: Any = None,
    columns_metadata: list = None,
    thread_id: str = None,
) -> Dict[str, Any]:
    """
    Analyze a modification request and return a proposal for user confirmation.
    
    This runs the graph until a proposal is generated (at propose_* node),
    then returns the proposal for user review.
    
    Args:
        prompt: User's modification request
        dashboard_config: Current dashboard configuration
        llm_client: OpenAI-compatible LLM client
        columns_metadata: Optional list of column info dicts
        thread_id: Session ID for state persistence
        
    Returns:
        Dict with intent, reasoning, proposed_changes, context_trace, session_id
    """
    if thread_id is None:
        thread_id = f"mod_{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}"
    
    initial_state: ModificationState = {
        "user_prompt": prompt,
        "dashboard_config": dashboard_config,
        "context_trace": [{
            "step": "user_prompt",
            "source": "user",
            "content": prompt,
            "timestamp": datetime.utcnow().isoformat(),
        }],
        "columns_metadata": columns_metadata or [],
        "existing_widgets": None,
        "dataset_name": None,
        "intent": None,
        "audience": None,
        "proposed_changes": [],
        "reasoning": "",
        "widgets_to_add": [],
        "widgets_to_remove": [],
        "widgets_to_modify": [],
        "calculated_columns": [],
        "layout_plan": None,
        "awaiting_confirmation": False,
        "user_confirmed": False,
        "user_feedback": None,
    }
    
    config = {
        "configurable": {
            "thread_id": thread_id,
            "llm_client": llm_client,
        }
    }
    
    # Run graph until it ends (at propose_* node)
    result = modification_graph.invoke(initial_state, config)
    
    return {
        "session_id": thread_id,
        "intent": result.get("intent"),
        "audience": result.get("audience"),
        "reasoning": result.get("reasoning", ""),
        "proposed_changes": result.get("proposed_changes", []),
        "context_trace": result.get("context_trace", []),
        "requires_confirmation": result.get("awaiting_confirmation", True),
    }


def refine_modification_request(
    feedback: str,
    thread_id: str,
    llm_client: Any = None,
) -> Dict[str, Any]:
    """
    Refine a modification request based on user feedback.
    
    This continues the graph from where it paused, adds user feedback,
    and generates a new proposal.
    
    Args:
        feedback: User's feedback on the previous proposal
        thread_id: Session ID from previous request
        llm_client: OpenAI-compatible LLM client
        
    Returns:
        Dict with updated intent, reasoning, proposed_changes, context_trace
    """
    config = {
        "configurable": {
            "thread_id": thread_id,
            "llm_client": llm_client,
        }
    }
    
    # Get current state
    current_state = modification_graph.get_state(config)
    if not current_state or not current_state.values:
        return {
            "session_id": thread_id,
            "error": "Session not found",
            "reasoning": "Could not find the modification session. Please start a new request.",
            "proposed_changes": [],
            "context_trace": [],
            "requires_confirmation": False,
        }
    
    state_values = dict(current_state.values)
    
    # Add the user feedback to state
    state_values["user_feedback"] = feedback
    state_values["user_confirmed"] = False
    
    # Manually run the refine node to process feedback and add to context
    # This ensures the feedback is properly added to context_trace
    state_values = refine_node(state_values)
    
    # Update the graph state with the refined state, telling LangGraph
    # that this update is coming "as if" from the refine node.
    # This allows the graph to continue from after refine (-> propose_*)
    modification_graph.update_state(config, state_values, as_node="refine")
    
    # Now invoke the graph - it will continue from after refine node,
    # routing to the appropriate propose_* node based on intent
    result = modification_graph.invoke(None, config)
    
    # Get final state
    final_state = modification_graph.get_state(config)
    result = final_state.values if final_state else {}
    
    return {
        "session_id": thread_id,
        "intent": result.get("intent"),
        "audience": result.get("audience"),
        "reasoning": result.get("reasoning", ""),
        "proposed_changes": result.get("proposed_changes", []),
        "context_trace": result.get("context_trace", []),
        "requires_confirmation": result.get("awaiting_confirmation", True),
    }


def confirm_modification(
    thread_id: str,
    llm_client: Any = None,
) -> Dict[str, Any]:
    """
    Confirm and apply the proposed modifications.
    
    This continues the graph to execute_changes and plan_layout nodes.
    
    Args:
        thread_id: Session ID from previous request
        llm_client: OpenAI-compatible LLM client
        
    Returns:
        Dict with updated dashboard_config, layout_plan, context_trace
    """
    config = {
        "configurable": {
            "thread_id": thread_id,
            "llm_client": llm_client,
        }
    }
    
    # Get current state
    current_state = modification_graph.get_state(config)
    if not current_state or not current_state.values:
        return {
            "session_id": thread_id,
            "success": False,
            "error": "Session not found",
        }
    
    state_values = current_state.values
    
    # Update state to mark as confirmed
    update_state: Dict[str, Any] = {
        "user_confirmed": True,
        "awaiting_confirmation": False,
    }
    modification_graph.update_state(config, update_state)
    
    # Manually run execute_changes and plan_layout
    # Since the graph ended at propose_*, we need to manually invoke these
    state_values.update(update_state)
    
    # Execute changes
    state_values = execute_changes_node(state_values)
    
    # Plan layout
    state_values = plan_layout_node(state_values)
    
    return {
        "session_id": thread_id,
        "success": True,
        "dashboard_config": state_values.get("dashboard_config"),
        "layout_plan": state_values.get("layout_plan"),
        "context_trace": state_values.get("context_trace", []),
        "widgets_added": len(state_values.get("widgets_to_add", [])),
        "widgets_removed": len(state_values.get("widgets_to_remove", [])),
        "widgets_modified": len(state_values.get("widgets_to_modify", [])),
    }
