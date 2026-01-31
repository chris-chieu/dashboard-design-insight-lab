"""
Dashboard Modification Package (LangGraph-based)

This package provides AI-powered dashboard modification using LangGraph state machine.
It replaces the monolithic dashboard_modification.py with a tool-based architecture.
"""

from .graph import (
    analyze_modification_request,
    refine_modification_request,
    confirm_modification,
)

__all__ = [
    "analyze_modification_request",
    "refine_modification_request",
    "confirm_modification",
]
