---
name: LangGraph Dashboard Modification Refactor
overview: Refactor the monolithic dashboard_modification.py into a LangGraph state-machine architecture with intent-first analysis, tool validation, auto-complete support, and proper file separation.
todos:
  - id: phase1-deps
    content: Add LangGraph dependencies to pyproject.toml and create package structure
    status: pending
  - id: phase2-schemas
    content: Create Pydantic schemas for widget configs, state, and modification results
    status: pending
  - id: phase3-validator
    content: Create column validator with similarity matching
    status: pending
  - id: phase4-tools
    content: Create LangGraph tools (column_tools, widget_tools, layout_tools)
    status: pending
  - id: phase5-state
    content: Create LangGraph typed state with TypedDict
    status: pending
  - id: phase6-graph
    content: Create LangGraph state machine with nodes and conditional edges
    status: pending
  - id: phase7-prompts
    content: Create intent-aware agent prompt with audience support
    status: pending
  - id: phase8-router
    content: Update router.py with feature flag for gradual rollout
    status: pending
  - id: phase9-apply
    content: Move apply_modifications to new package
    status: pending
  - id: phase10-test
    content: Test new implementation and remove legacy code
    status: pending
isProject: false
---

# LangGraph Dashboard Modification Refactor

## Current State

The dashboard modification system lives in a single 1260-line file ([dashboard_modification.py](src/new_intelligent_embedded_dashboard/backend/services/dashboard_modification.py)) with:

- 3 LLM calls (analyze, refine, layout)
- 1 large monolithic prompt (~190 lines)
- No column validation (LLM can hallucinate column names)
- Widget creation delegated to existing widget modules

## Why LangGraph over LangChain AgentExecutor

| Aspect | LangChain AgentExecutor | LangGraph |

|--------|------------------------|-----------|

| Architecture | Agent + Tools (reactive) | State machine (graph nodes/edges) |

| Flow control | LLM decides everything | Explicit conditional routing |

| State management | Basic (tool returns) | First-class TypedDict state |

| Human-in-the-loop | Awkward | Native support with interrupts |

| Intent analysis | LLM must figure it out | Explicit analyze node first |

## Target Architecture

```mermaid
flowchart TB
    A[User Prompt] --> B[Analyze Intent]
    B --> C{Intent Type?}
    
    C -->|Title/Style| D[Modify Node]
    C -->|Remove| E[Remove Node]
    C -->|Layout Only| F[Layout Node]
    C -->|Add Widget| G[Fetch Columns]
    C -->|Change Data| G
    C -->|Auto-Complete| H[Auto-Complete Node]
    
    G --> I[Add/Modify Node]
    H --> I
    
    I --> J{Added Widgets?}
    J -->|Yes| F
    J -->|No| K[Human Review]
    
    D --> K
    E --> K
    F --> K
    
    K --> L{Confirmed?}
    L -->|Yes| M[Apply Node]
    L -->|No| N[Refine Loop]
    N --> B
    M --> O[Done]
```

## Intent Types Supported

| Intent | Example Prompts | Needs Columns? | Needs Widgets? |

|--------|-----------------|----------------|----------------|

| Title/Style | "Change title to Sales Overview" | No | Yes |

| Remove | "Remove the duplicate pie chart" | No | Yes |

| Layout Only | "Put filters at the top" | No | Yes |

| Add Widget | "Add a counter for total tickets" | Yes | No |

| Change Data | "Show status instead of priority" | Yes | Yes |

| Auto-Complete | "Complete dashboard for leadership" | Yes | Yes |

## Auto-Complete Audience Awareness

When user asks to "complete my dashboard for [audience]":

| Audience | Widget Focus |

|----------|--------------|

| Leadership/Board | Counters (KPIs), Trend lines, Summary pie charts |

| Analysts/Data Team | Detailed tables, Pivots, Filters, Breakdown charts |

| Operations/Managers | Status charts, Action tables, Time trends |

## New File Structure

```
backend/services/
├── dashboard_modification.py          # DEPRECATED - keep temporarily as _legacy.py
├── dashboard_modification/            # NEW PACKAGE
│   ├── __init__.py                    # Public API exports
│   ├── graph.py                       # LangGraph state machine definition
│   ├── state.py                       # TypedDict state definition
│   ├── nodes/
│   │   ├── __init__.py
│   │   ├── analyze_intent.py          # Intent analysis node
│   │   ├── fetch_context.py           # Fetch columns/existing widgets
│   │   ├── widget_actions.py          # Add/remove/modify widget nodes
│   │   ├── auto_complete.py           # Auto-complete with audience awareness
│   │   ├── layout.py                  # Layout planning node
│   │   └── apply.py                   # Apply modifications node
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── column_tools.py            # get_columns, create_calculated_column
│   │   ├── widget_tools.py            # add_widget, remove_widget, modify_widget
│   │   └── layout_tools.py            # plan_layout
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── widget_schemas.py          # Pydantic models for widget configs
│   │   ├── state_schema.py            # TypedDict for graph state
│   │   └── intent_schema.py           # Intent classification schema
│   ├── validators/
│   │   ├── __init__.py
│   │   └── column_validator.py        # Column existence validation
│   └── prompts/
│       ├── __init__.py
│       ├── intent_prompt.py           # Intent analysis prompt
│       ├── widget_prompt.py           # Widget action prompts
│       └── auto_complete_prompt.py    # Audience-aware completion prompt
```

## Phase 1: Add Dependencies and Create Package Structure

**Files to create:**

- `backend/services/dashboard_modification/__init__.py`
- `backend/services/dashboard_modification/nodes/__init__.py`
- `backend/services/dashboard_modification/tools/__init__.py`
- `backend/services/dashboard_modification/schemas/__init__.py`
- `backend/services/dashboard_modification/validators/__init__.py`
- `backend/services/dashboard_modification/prompts/__init__.py`

**Dependencies to add to pyproject.toml:**

```toml
"langgraph>=0.2.0",
"langchain-core>=0.3.0",
```

## Phase 2: Create Pydantic Schemas

**File: `schemas/widget_schemas.py`**

Define strict schemas for each widget type:

```python
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Literal

class CounterConfig(BaseModel):
    value_column: str
    aggregation: Literal["COUNT", "SUM", "AVG", "MAX", "MIN", "NONE"]
    title: Optional[str] = None

class BarChartConfig(BaseModel):
    x_column: str
    y_column: str
    aggregation: Literal["COUNT", "SUM", "AVG", "MAX", "MIN", "NONE"] = "COUNT"
    color_column: Optional[str] = None
    title: Optional[str] = None

# ... similar for LineChart, PieChart, Table, Filter, Pivot
```

**File: `schemas/modification_schemas.py`**

```python
class WidgetAction(BaseModel):
    action: Literal["add", "remove", "modify"]
    widget_type: Optional[str] = None
    config: Optional[dict] = None
    widget_name: Optional[str] = None
    position: Optional[dict] = None
    reason: str

class ModificationResult(BaseModel):
    success: bool
    message: str
    widget_id: Optional[str] = None
    error: Optional[str] = None
    suggestions: Optional[List[str]] = None
```

## Phase 3: Create Column Validator

**File: `validators/column_validator.py`**

```python
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

@dataclass
class ValidationResult:
    is_valid: bool
    error: Optional[str] = None
    suggestions: Optional[List[str]] = None

class ColumnValidator:
    def __init__(self, available_columns: List[Dict[str, Any]]):
        self.columns = {col["name"]: col for col in available_columns}
        self.column_names = set(self.columns.keys())
    
    def validate_column(self, column_name: str) -> ValidationResult:
        if column_name in self.column_names:
            return ValidationResult(is_valid=True)
        
        # Find similar columns for suggestions
        suggestions = self._find_similar(column_name)
        return ValidationResult(
            is_valid=False,
            error=f"Column '{column_name}' does not exist",
            suggestions=suggestions
        )
    
    def validate_config(self, config: dict) -> ValidationResult:
        """Validate all column references in a widget config."""
        column_fields = ["value_column", "x_column", "y_column", 
                        "category_column", "color_column", "column", "filter_column"]
        # ... validation logic
```

## Phase 4: Create LangChain Tools

**File: `tools/column_tools.py`**

```python
from langchain.tools import tool
from typing import List, Dict

@tool
def get_available_columns() -> List[Dict]:
    """Get all available columns from the dataset with their types and descriptions.
    
    Returns a list of columns with name, type, and whether it's a measure.
    Always call this before creating widgets to know what columns are available.
    """
    # Access columns from agent state
    return _get_state().columns_metadata

@tool
def create_calculated_column(display_name: str, expression: str, description: str) -> Dict:
    """Create a calculated column using a SQL expression.
    
    Use this when you need a column that doesn't exist but can be computed.
    Supported functions: timediff, datediff, CASE WHEN, COALESCE, basic math.
    
    Args:
        display_name: Name for the new column
        expression: SQL expression (e.g., "timediff(MINUTE, created_time, resolution_time)")
        description: Description of what this column represents
    """
    # Validate expression and add to state
    ...
```

**File: `tools/widget_tools.py`**

```python
from langchain.tools import tool
from ..validators.column_validator import ColumnValidator
from ..schemas.widget_schemas import CounterConfig, BarChartConfig
from ...widgets import create_counter_widget, create_bar_chart_widget

@tool
def add_widget(widget_type: str, config: dict) -> dict:
    """Add a new widget to the dashboard.
    
    Args:
        widget_type: One of: counter, bar_chart, line_chart, pie_chart, table, filter, pivot
        config: Widget configuration (varies by type)
    
    Returns:
        Success with widget_id, or error with suggestions
    """
    state = _get_state()
    validator = ColumnValidator(state.columns_metadata)
    
    # Validate all column references
    validation = validator.validate_config(config)
    if not validation.is_valid:
        return {
            "success": False,
            "error": validation.error,
            "suggestions": validation.suggestions
        }
    
    # Create widget using existing functions
    widget = _create_widget(widget_type, config, state.dataset_name)
    state.widgets_to_add.append(widget)
    
    return {"success": True, "widget_id": widget["name"], "message": f"Added {widget_type}"}

@tool
def remove_widget(widget_name: str = None, position: dict = None) -> dict:
    """Remove a widget from the dashboard.
    
    Args:
        widget_name: The widget's internal name (e.g., "pie_status_7feac7c2")
        position: {"x": 0, "y": 0} - Use for duplicates with same title
    """
    ...

@tool
def modify_widget(widget_name: str, widget_type: str, new_config: dict) -> dict:
    """Modify an existing widget's configuration.
    
    Args:
        widget_name: The widget to modify
        widget_type: New type (can be same or different)
        new_config: New configuration
    """
    ...
```

**File: `tools/layout_tools.py`**

```python
@tool
def plan_layout() -> dict:
    """Plan optimal positions for all widgets on the dashboard grid.
    
    Call this after all add/remove/modify operations are complete.
    Assigns positions following visual hierarchy: filters at top, counters below,
    charts in middle, tables at bottom.
    """
    # Uses existing plan_layout logic with LLM call
    ...
```

## Phase 5: Create LangGraph State

**File: `schemas/state_schema.py`**

LangGraph uses TypedDict for state (not dataclass):

```python
from typing import TypedDict, List, Dict, Any, Optional, Literal

class ModificationState(TypedDict):
    """State passed between nodes in the graph."""
    # Input
    user_prompt: str
    dashboard_config: Dict[str, Any]
    
    # Context (fetched conditionally)
    columns_metadata: Optional[List[Dict[str, Any]]]
    existing_widgets: Optional[List[Dict[str, Any]]]
    dataset_name: Optional[str]
    
    # Intent analysis
    intent: Optional[Literal["title_change", "remove", "layout_only", 
                             "add_widget", "change_data", "auto_complete"]]
    audience: Optional[Literal["leadership", "analysts", "operations", "general"]]
    
    # Reasoning (shown to user before confirmation)
    reasoning: str
    proposed_changes: List[Dict[str, Any]]
    
    # Accumulated modifications
    widgets_to_add: List[Dict]
    widgets_to_remove: List[Dict]
    widgets_to_modify: List[Dict]
    calculated_columns: List[Dict]
    layout_plan: Optional[Dict]
    
    # Flow control
    needs_columns: bool
    needs_layout: bool
    awaiting_confirmation: bool
    confirmed: bool
    user_feedback: Optional[str]  # For refine loop
    
    # Messages for conversation history
    messages: List[Dict[str, str]]
```

## Phase 6: Create LangGraph State Machine

**File: `graph.py`**

```python
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from .schemas.state_schema import ModificationState
from .nodes import (
    analyze_intent_node,
    fetch_columns_node,
    fetch_widgets_node,
    add_widget_node,
    remove_widget_node,
    modify_widget_node,
    auto_complete_node,
    layout_node,
    apply_node,
    refine_node,
)

def route_by_intent(state: ModificationState) -> str:
    """Route to appropriate node based on analyzed intent."""
    intent = state.get("intent")
    
    if intent == "title_change":
        return "modify_widget"
    elif intent == "remove":
        return "remove_widget"
    elif intent == "layout_only":
        return "layout"
    elif intent in ("add_widget", "change_data"):
        return "fetch_columns"
    elif intent == "auto_complete":
        return "fetch_context"  # Needs both columns and existing widgets
    else:
        return "fetch_columns"  # Default: fetch columns for safety

def route_after_action(state: ModificationState) -> str:
    """Route after widget actions - layout if adding, otherwise review."""
    if state.get("needs_layout") and state.get("widgets_to_add"):
        return "layout"
    return "human_review"

def route_after_review(state: ModificationState) -> str:
    """Route based on user confirmation or feedback."""
    if state.get("confirmed"):
        return "apply"
    elif state.get("user_feedback"):
        return "refine"
    return END  # Cancelled

def build_modification_graph():
    """Build the LangGraph state machine for dashboard modifications."""
    
    graph = StateGraph(ModificationState)
    
    # Add nodes
    graph.add_node("analyze_intent", analyze_intent_node)
    graph.add_node("fetch_columns", fetch_columns_node)
    graph.add_node("fetch_context", fetch_widgets_node)  # Columns + widgets
    graph.add_node("add_widget", add_widget_node)
    graph.add_node("remove_widget", remove_widget_node)
    graph.add_node("modify_widget", modify_widget_node)
    graph.add_node("auto_complete", auto_complete_node)
    graph.add_node("layout", layout_node)
    graph.add_node("apply", apply_node)
    graph.add_node("refine", refine_node)
    
    # Set entry point
    graph.set_entry_point("analyze_intent")
    
    # Add conditional edges from analyze_intent
    graph.add_conditional_edges(
        "analyze_intent",
        route_by_intent,
        {
            "modify_widget": "modify_widget",
            "remove_widget": "remove_widget",
            "layout": "layout",
            "fetch_columns": "fetch_columns",
            "fetch_context": "fetch_context",
        }
    )
    
    # After fetching columns, go to add/modify widget
    graph.add_edge("fetch_columns", "add_widget")
    
    # After fetching full context, go to auto_complete
    graph.add_edge("fetch_context", "auto_complete")
    
    # After auto_complete, go to layout (it adds widgets)
    graph.add_edge("auto_complete", "layout")
    
    # After widget actions, conditional: layout or review
    graph.add_conditional_edges("add_widget", route_after_action, 
                                {"layout": "layout", "human_review": END})
    graph.add_conditional_edges("modify_widget", route_after_action,
                                {"layout": "layout", "human_review": END})
    graph.add_conditional_edges("remove_widget", route_after_action,
                                {"layout": "layout", "human_review": END})
    
    # Layout always goes to end (human review happens at interrupt)
    graph.add_edge("layout", END)
    
    # Refine goes back to analyze_intent
    graph.add_edge("refine", "analyze_intent")
    
    # Apply goes to end
    graph.add_edge("apply", END)
    
    # Compile with memory for conversation persistence
    # interrupt_before=["apply"] pauses for human confirmation
    memory = MemorySaver()
    return graph.compile(checkpointer=memory, interrupt_before=["apply"])

# Main entry point
modification_graph = build_modification_graph()

def analyze_modification_request(
    prompt: str, 
    dashboard_config: dict, 
    llm_client,
    columns_metadata: list = None,
    thread_id: str = None,
) -> dict:
    """Main entry point - runs the graph until human review interrupt."""
    
    initial_state = {
        "user_prompt": prompt,
        "dashboard_config": dashboard_config,
        "columns_metadata": columns_metadata,
        "existing_widgets": None,
        "dataset_name": None,
        "intent": None,
        "audience": None,
        "reasoning": "",
        "proposed_changes": [],
        "widgets_to_add": [],
        "widgets_to_remove": [],
        "widgets_to_modify": [],
        "calculated_columns": [],
        "layout_plan": None,
        "needs_columns": False,
        "needs_layout": False,
        "awaiting_confirmation": False,
        "confirmed": False,
        "user_feedback": None,
        "messages": [],
    }
    
    config = {"configurable": {"thread_id": thread_id or "default"}}
    
    # Run until interrupt (before apply)
    result = modification_graph.invoke(initial_state, config)
    
    return {
        "reasoning": result["reasoning"],
        "proposed_changes": result["proposed_changes"],
        "modifications": {
            "add": result["widgets_to_add"],
            "remove": result["widgets_to_remove"],
            "modify": result["widgets_to_modify"],
        },
        "columns": result["calculated_columns"],
        "layout_plan": result["layout_plan"],
        "thread_id": thread_id,
    }

def refine_modification_request(
    feedback: str,
    thread_id: str,
) -> dict:
    """Continue the graph with user feedback for refinement."""
    
    config = {"configurable": {"thread_id": thread_id}}
    
    # Update state with feedback and re-run
    result = modification_graph.invoke(
        {"user_feedback": feedback, "confirmed": False},
        config,
    )
    
    return {
        "reasoning": result["reasoning"],
        "proposed_changes": result["proposed_changes"],
        "modifications": {
            "add": result["widgets_to_add"],
            "remove": result["widgets_to_remove"],
            "modify": result["widgets_to_modify"],
        },
        "columns": result["calculated_columns"],
        "layout_plan": result["layout_plan"],
        "thread_id": thread_id,
    }

def confirm_modification(thread_id: str) -> dict:
    """Resume graph with confirmation to apply changes."""
    
    config = {"configurable": {"thread_id": thread_id}}
    
    # Update state with confirmation and resume
    result = modification_graph.invoke(
        {"confirmed": True, "user_feedback": None},
        config,
    )
    
    return result
```

## Phase 7: Create Intent-Aware Prompts

**File: `prompts/intent_prompt.py`**

Used by the `analyze_intent` node to classify the user request:

```python
INTENT_ANALYSIS_PROMPT = """Analyze the user's dashboard modification request and classify their intent.

## INTENT TYPES

1. **title_change** - Changing display properties (title, styling)
   - Examples: "Change the title to...", "Rename the chart...", "Update the label..."

2. **remove** - Deleting widgets
   - Examples: "Remove the duplicate...", "Delete the pie chart...", "Get rid of..."

3. **layout_only** - Reorganizing positions without content changes
   - Examples: "Put filters at the top", "Rearrange the layout", "Move counters above charts"

4. **add_widget** - Adding new specific widgets
   - Examples: "Add a counter for...", "Create a bar chart showing...", "I need a filter for..."

5. **change_data** - Modifying which data a widget displays
   - Examples: "Show status instead of priority", "Change the x-axis to...", "Use a different column"

6. **auto_complete** - Suggesting widgets based on context
   - Examples: "Complete my dashboard", "What am I missing?", "Suggest widgets for my meeting"
   - Keywords: "complete", "missing", "suggest", "for my meeting", "for leadership"

## AUDIENCE DETECTION (for auto_complete only)

If auto_complete, also detect the audience:
- **leadership** - Board, executives, management ("leadership", "board", "executives", "manager")
- **analysts** - Data team, analysts ("analysts", "data team", "technical")
- **operations** - Day-to-day operations ("operations", "team", "daily")
- **general** - No specific audience mentioned

## RESPONSE FORMAT

Return JSON:
{
    "intent": "title_change|remove|layout_only|add_widget|change_data|auto_complete",
    "audience": "leadership|analysts|operations|general",  // Only for auto_complete
    "reasoning": "Brief explanation of why this intent was chosen",
    "needs_columns": true|false,  // Does this intent require column info?
    "needs_existing_widgets": true|false  // Does this intent require existing widget info?
}
"""
```

**File: `prompts/widget_prompt.py`**

Used by widget action nodes:

```python
WIDGET_ACTION_PROMPT = """You are modifying a Databricks Lakeview dashboard.

## AVAILABLE COLUMNS
{columns_list}

## EXISTING WIDGETS  
{widgets_list}

## USER REQUEST
{user_prompt}

## RULES
- ONLY use columns from the Available Columns list above
- For measures (marked [MEASURE]), use aggregation "NONE"
- For dimensions (marked [DIMENSION]), use for grouping or COUNT

Generate the widget configuration needed to fulfill the request.
"""
```

**File: `prompts/auto_complete_prompt.py`**

Used by auto_complete node with audience awareness:

```python
AUTO_COMPLETE_PROMPT = """You are suggesting widgets to complete a dashboard.

## AVAILABLE COLUMNS
{columns_list}

## EXISTING WIDGETS (already on dashboard)
{widgets_list}

## AUDIENCE: {audience}

## AUDIENCE GUIDELINES

**Leadership/Board:**
- Focus on high-level KPIs (counters showing totals, averages)
- Trend lines (month-over-month, year-over-year)
- Summary pie charts (distribution by key categories)
- AVOID: Detailed tables, complex pivots, too many filters

**Analysts/Data Team:**
- Detailed tables with multiple columns
- Pivot tables for cross-dimensional analysis
- Multiple filters for interactive exploration
- Bar charts for comparisons
- OK to include complexity

**Operations/Managers:**
- Status breakdowns (pie/bar charts by status)
- Time-based trends (daily/weekly patterns)
- Tables with actionable items
- Filters for their specific scope

**General (no specific audience):**
- Balanced mix: 1-2 counters, 1 trend chart, 1 breakdown chart
- One table or pivot for details
- Essential filters only

## TASK

1. Identify columns NOT yet visualized
2. Suggest 3-5 widgets that would add value for {audience}
3. Avoid duplicating existing widgets
4. Focus on the most impactful visualizations

Return JSON array of widget configurations to add.
"""
```

## Phase 8: Update Router Integration

**File: `router.py`**

Update imports and endpoints to use the new LangGraph package:

```python
# OLD
from .services.dashboard_modification import (
    analyze_modification_request,
    refine_modification_request,
    apply_modifications,
    plan_layout,
    _extract_current_widgets,
)

# NEW - LangGraph handles the full flow
from .services.dashboard_modification import (
    analyze_modification_request,
    refine_modification_request,
    confirm_modification,
)
```

**Updated endpoint flow:**

```python
@api.post("/modify", operation_id="modifyDashboard")
def modify_dashboard(...):
    # Start the graph - runs until human review interrupt
    result = analyze_modification_request(
        prompt=prompt,
        dashboard_config=serialized,
        llm_client=llm_client,
        columns_metadata=columns_metadata,
        thread_id=session_id,  # LangGraph uses this for state persistence
    )
    
    # Return reasoning for user review
    return AgentResponse(
        reasoning=result["reasoning"],
        proposed_result=result["proposed_changes"],
        requires_confirmation=True,
        session_id=session_id,
    )

@api.post("/modify/{session_id}/refine", operation_id="refineModification")
def refine_modification(session_id: str, request: RefineRequest):
    # Continue graph with feedback - loops back to analyze
    result = refine_modification_request(
        feedback=request.feedback,
        thread_id=session_id,
    )
    
    return AgentResponse(
        reasoning=result["reasoning"],
        proposed_result=result["proposed_changes"],
        requires_confirmation=True,
        session_id=session_id,
    )

@api.post("/modify/{session_id}/confirm", operation_id="confirmModification")
def confirm_modification_endpoint(session_id: str, request: ConfirmRequest):
    if not request.confirmed:
        return {"success": False, "message": "Cancelled"}
    
    # Resume graph - applies changes
    result = confirm_modification(thread_id=session_id)
    
    # Update dashboard via Lakeview API
    # ...
    
    return {"success": True, "dashboard_id": dashboard_id}
```

**Key difference:** LangGraph's checkpointer handles state persistence via `thread_id`, so we don't need to manually store/retrieve session state.

## Phase 9: Update apply_modifications

Move `apply_modifications` to the new package as part of the `apply` node:

**File: `nodes/apply.py`**

```python
from ..validators.column_validator import ColumnValidator
from ...widgets import (
    create_counter_widget, create_bar_chart_widget, 
    create_line_chart_widget, create_pie_chart_widget,
    create_table_widget, create_filter_widget, create_pivot_widget,
)

def apply_node(state: ModificationState) -> ModificationState:
    """Apply all modifications to the dashboard config."""
    
    dashboard_config = state["dashboard_config"]
    
    # Apply removals
    for widget in state["widgets_to_remove"]:
        _remove_widget(dashboard_config, widget)
    
    # Apply modifications
    for widget in state["widgets_to_modify"]:
        _modify_widget(dashboard_config, widget)
    
    # Apply additions with layout positions
    layout = state.get("layout_plan", {}).get("layout", [])
    for widget in state["widgets_to_add"]:
        position = _get_position_from_layout(widget, layout)
        _add_widget(dashboard_config, widget, position)
    
    # Add calculated columns
    for col in state["calculated_columns"]:
        _add_calculated_column(dashboard_config, col)
    
    return {**state, "dashboard_config": dashboard_config}
```

## Migration Strategy

1. Rename existing file: `dashboard_modification.py` → `dashboard_modification_legacy.py`
2. Create new package: `dashboard_modification/`
3. Add feature flag to switch between implementations
4. Test thoroughly with both implementations
5. Remove legacy file once stable
```python
# In router.py
USE_LANGGRAPH = os.getenv("USE_LANGGRAPH_MODIFICATION", "false").lower() == "true"

if USE_LANGGRAPH:
    from .services.dashboard_modification import (
        analyze_modification_request,
        refine_modification_request,
        confirm_modification,
    )
else:
    from .services.dashboard_modification_legacy import (
        analyze_modification_request,
        refine_modification_request,
        apply_modifications,
    )
```


## Benefits of This Refactor

| Aspect | Before | After |

|--------|--------|-------|

| Architecture | Monolithic prompt | State machine with nodes |

| Intent Analysis | None (LLM guesses) | Explicit first node |

| Column validation | None (hallucination) | Tool-level validation |

| Flow control | LLM decides | Explicit conditional edges |

| Human-in-the-loop | Manual state management | Built-in `interrupt_before` |

| Refine loop | Separate function | Edge back to analyze node |

| Auto-complete | Not supported | Audience-aware node |

| Prompt size | ~190 lines | ~30 lines |

| Error handling | JSON parse failures | Structured tool errors |

| Debugging | Hard (single LLM call) | Easy (trace tool calls) |

| File organization | 1 file, 1260 lines | 10+ files, ~100 lines each |

| Extensibility | Modify monolith | Add new tools |
