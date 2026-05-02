"""
Graph Nodes Package

Contains all node functions for the LangGraph state machine.
"""

from .fetch_columns import fetch_columns_node
from .classify_intent import classify_intent_node
from .propose_add import propose_add_node
from .propose_remove import propose_remove_node
from .propose_modify import propose_modify_node
from .propose_modify_agent import propose_modify_agent_node  # NEW: Tool-calling version
from .propose_improve import propose_improve_node
from .execute_changes import execute_changes_node
from .plan_layout import plan_layout_node
from .refine import refine_node

__all__ = [
    "fetch_columns_node",
    "classify_intent_node",
    "propose_add_node",
    "propose_remove_node",
    "propose_modify_node",
    "propose_modify_agent_node",  # NEW: Tool-calling version
    "propose_improve_node",
    "execute_changes_node",
    "plan_layout_node",
    "refine_node",
]
