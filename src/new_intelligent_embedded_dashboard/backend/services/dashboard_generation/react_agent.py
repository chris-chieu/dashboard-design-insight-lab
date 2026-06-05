"""
ReAct dashboard generator.

A hand-rolled Reason -> Act -> Observe loop over the OpenAI-compatible
``llm_client``. The agent probes the real table with read-only SQL tools, then
emits the SAME ``ai_suggestion`` schema the legacy single-shot path produces and
hands it to ``build_dashboard_from_suggestion`` so all widget/layout code is reused.
"""

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from ...config import conf
from ..ai_dashboard_generator import build_dashboard_from_suggestion
from .probe_tools import ProbeRunner
from .prompts import build_columns_info, build_react_system_prompt

logger = logging.getLogger(__name__)

_AGG_ENUM = ["COUNT", "SUM", "AVG", "MAX", "MIN", "NONE"]

# OpenAI-style tool schemas exposed to the model.
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "table_overview",
            "description": "Row count and a few sample rows of the table, to understand the real data.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sample_rows": {"type": "integer", "description": "How many sample rows (1-5).", "default": 3}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "profile_column",
            "description": "Profile one column: distinct_count, null_pct, numeric min/max/avg or top categorical "
            "values, plus looks_like_id / high_cardinality flags.",
            "parameters": {
                "type": "object",
                "properties": {"column_name": {"type": "string"}},
                "required": ["column_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_query",
            "description": "Run a single read-only SELECT (auto-LIMITed) to sanity-check a candidate metric.",
            "parameters": {
                "type": "object",
                "properties": {"select_statement": {"type": "string"}},
                "required": ["select_statement"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finalize_dashboard",
            "description": "Submit the final dashboard widget spec. Ends the loop. Only include widgets that the "
            "data supports; set unused widgets to null and counters to [].",
            "parameters": {
                "type": "object",
                "properties": {
                    "dashboard_name": {"type": "string"},
                    "reasoning": {
                        "type": "string",
                        "description": "Reference concrete observations (cardinality, ranges, null rates).",
                    },
                    "counters": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "value_column": {"type": "string"},
                                "aggregation": {"type": "string", "enum": _AGG_ENUM},
                                "label": {"type": "string"},
                                "reason": {"type": "string"},
                            },
                            "required": ["value_column", "aggregation", "label"],
                        },
                    },
                    "filter": {
                        "type": ["object", "null"],
                        "properties": {"column": {"type": "string"}, "reason": {"type": "string"}},
                    },
                    "table": {
                        "type": ["object", "null"],
                        "properties": {
                            "columns": {"type": "array", "items": {"type": "string"}},
                            "reason": {"type": "string"},
                        },
                    },
                    "bar_chart": {
                        "type": ["object", "null"],
                        "properties": {
                            "x_column": {"type": "string"},
                            "y_column": {"type": "string"},
                            "aggregation": {"type": "string", "enum": _AGG_ENUM},
                            "color_column": {"type": ["string", "null"]},
                            "title": {"type": "string"},
                            "reason": {"type": "string"},
                        },
                    },
                    "line_chart": {
                        "type": ["object", "null"],
                        "properties": {
                            "x_column": {"type": "string"},
                            "y_column": {"type": "string"},
                            "aggregation": {"type": "string", "enum": _AGG_ENUM},
                            "time_granularity": {
                                "type": "string",
                                "enum": ["YEAR", "QUARTER", "MONTH", "WEEK", "DAY", "HOUR"],
                            },
                            "color_column": {"type": ["string", "null"]},
                            "title": {"type": "string"},
                            "reason": {"type": "string"},
                        },
                    },
                    "pie_chart": {
                        "type": ["object", "null"],
                        "properties": {
                            "value_column": {"type": "string"},
                            "aggregation": {"type": "string", "enum": _AGG_ENUM},
                            "category_column": {"type": "string"},
                            "title": {"type": "string"},
                            "reason": {"type": "string"},
                        },
                    },
                    "pivot": {
                        "type": ["object", "null"],
                        "properties": {
                            "row_columns": {"type": "array", "items": {"type": "string"}},
                            "value_column": {"type": "string"},
                            "aggregation": {"type": "string", "enum": _AGG_ENUM},
                            "title": {"type": "string"},
                            "reason": {"type": "string"},
                        },
                    },
                },
                "required": ["dashboard_name", "reasoning"],
            },
        },
    },
]


def _assistant_to_dict(msg: Any) -> Dict[str, Any]:
    """Serialize an OpenAI assistant message (with tool calls) back into the history."""
    out: Dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
    if getattr(msg, "tool_calls", None):
        out["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.function.name, "arguments": tc.function.arguments},
            }
            for tc in msg.tool_calls
        ]
    return out


def generate_dashboard_react(
    *,
    prompt: str,
    all_columns: List[str],
    columns_types: List[Dict[str, Any]],
    dataset: Dict[str, Any],
    is_metric_view: bool,
    table_name: str,
    workspace_client: Any,
    warehouse_id: str,
    llm_client: Any,
    dashboard_manager: Any,
    infusion_data: Optional[Dict[str, Any]] = None,
    create_dashboard: bool = False,
    progress_callback: Optional[callable] = None,
    on_event: Optional[callable] = None,
    max_iterations: int = 12,
    query_budget: int = 10,
) -> Dict[str, Any]:
    """Run the ReAct loop and build a dashboard config from the agent's final spec.

    ``on_event``, if provided, is called with each trace entry the moment it is
    produced (reason/act/observe), enabling live streaming to the client.
    """

    trace: List[Dict[str, str]] = []

    def add_trace(step: str, source: str, content: str):
        entry = {"step": step, "source": source, "content": content, "timestamp": datetime.utcnow().isoformat()}
        trace.append(entry)
        if on_event:
            try:
                on_event(entry)
            except Exception:  # noqa: BLE001 - never let a consumer error break generation
                logger.debug("on_event callback raised; ignoring", exc_info=True)

    def update_progress(step: str, reasoning: str = "", details: Optional[List[str]] = None):
        if progress_callback:
            progress_callback(step, reasoning, details or [])

    runner = ProbeRunner(
        workspace_client=workspace_client,
        warehouse_id=warehouse_id,
        table_name=table_name,
        columns_types=columns_types,
        is_metric_view=is_metric_view,
        query_budget=query_budget,
    )

    columns_info = build_columns_info(columns_types, all_columns, is_metric_view)
    system_prompt = build_react_system_prompt(columns_info, is_metric_view, query_budget)

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]
    add_trace("user_prompt", "user", prompt)
    update_progress("Step 1: Inspecting your data with the ReAct agent...")

    final_suggestion: Optional[Dict[str, Any]] = None

    try:
        for i in range(max_iterations):
            force_finalize = (i == max_iterations - 1) or runner.budget_remaining() == 0
            tool_choice = (
                {"type": "function", "function": {"name": "finalize_dashboard"}}
                if force_finalize
                else "auto"
            )

            response = llm_client.chat.completions.create(
                model=conf.databricks.llm_model,
                messages=messages,
                tools=TOOLS,
                tool_choice=tool_choice,
                max_tokens=4000,
            )
            msg = response.choices[0].message
            messages.append(_assistant_to_dict(msg))

            if msg.content:
                add_trace(f"reason_{i}", "llm", msg.content[:800])

            tool_calls = getattr(msg, "tool_calls", None) or []
            if not tool_calls:
                # No tool call -> nudge the model to act or finalize.
                messages.append(
                    {
                        "role": "user",
                        "content": "Use a tool: probe with table_overview/profile_column/run_query, "
                        "or submit your spec with finalize_dashboard.",
                    }
                )
                continue

            for tc in tool_calls:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}

                if name == "finalize_dashboard":
                    final_suggestion = args
                    observation: Dict[str, Any] = {"status": "received"}
                elif name == "table_overview":
                    observation = runner.table_overview(sample_rows=args.get("sample_rows", 3))
                elif name == "profile_column":
                    observation = runner.profile_column(args.get("column_name", ""))
                elif name == "run_query":
                    observation = runner.run_query(args.get("select_statement", ""))
                else:
                    observation = {"error": f"Unknown tool '{name}'"}

                add_trace(f"act:{name}", "llm", json.dumps(args)[:400])
                add_trace(f"observe:{name}", "system", json.dumps(observation, default=str)[:700])
                if name == "finalize_dashboard":
                    update_progress("Step 2: Finalizing data-grounded dashboard plan...")
                else:
                    update_progress(f"Probed {name} ({runner.queries_used}/{query_budget} queries)")

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(observation, default=str),
                    }
                )

            if final_suggestion is not None:
                break

    except Exception as e:  # noqa: BLE001 - surface as a failed result like the legacy path
        logger.error("ReAct generation failed: %s", e, exc_info=True)
        return {
            "status": "failed",
            "error_type": type(e).__name__,
            "error_message": str(e),
            "context_trace": trace,
        }

    if final_suggestion is None:
        return {
            "status": "failed",
            "error_type": "NoFinalization",
            "error_message": "ReAct agent did not produce a dashboard spec within the iteration budget.",
            "context_trace": trace,
        }

    result = build_dashboard_from_suggestion(
        ai_suggestion=final_suggestion,
        all_columns=all_columns,
        columns_types=columns_types,
        dataset=dataset,
        is_metric_view=is_metric_view,
        infusion_data=infusion_data,
        dashboard_manager=dashboard_manager,
        create_dashboard=create_dashboard,
        progress_callback=progress_callback,
    )
    result["context_trace"] = trace
    result["queries_used"] = runner.queries_used
    return result
