"""
Schemas Package

Contains Pydantic models and TypedDict definitions for the modification flow.
"""

from .state_schema import ModificationState, ContextEntry
from .widget_schemas import (
    CounterConfig,
    BarChartConfig,
    LineChartConfig,
    PieChartConfig,
    TableConfig,
    FilterConfig,
    PivotConfig,
    WidgetProposal,
    ModificationResult,
)

__all__ = [
    # State
    "ModificationState",
    "ContextEntry",
    # Widget configs
    "CounterConfig",
    "BarChartConfig",
    "LineChartConfig",
    "PieChartConfig",
    "TableConfig",
    "FilterConfig",
    "PivotConfig",
    # Results
    "WidgetProposal",
    "ModificationResult",
]
