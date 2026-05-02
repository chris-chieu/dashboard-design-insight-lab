"""
Propose Modify Node (REFACTORED with Tool Calling)

Uses LangGraph ReAct pattern: LLM calls tools iteratively instead of massive prompts.
"""

import json
import logging
from typing import Dict, Any, List

from langchain_core.runnables import RunnableConfig
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from ..schemas.state_schema import ModificationState
from ..state import add_to_context
from ..tools import (
    get_dataset_columns,
    get_column_info,
    find_widget,
    modify_widget,
    create_calculated_column,
)
from ..tools.column_tools import set_tool_state

logger = logging.getLogger(__name__)


# Simple, focused system prompt (no massive column lists!)
MODIFY_AGENT_PROMPT = """You are a dashboard modification assistant. Your job is to help users modify existing widgets.

## Your Tools

You have access to these tools:
- get_dataset_columns() - Get list of available columns
- get_column_info(column_name) - Get details about a specific column
- find_widget(search_term) - Find a widget by name/title
- modify_widget(...) - Modify a widget's configuration
- create_calculated_column(...) - Create a new calculated column if needed

## Your Process

1. **Understand the request**: What does the user want to change?
2. **Find the widget**: Use find_widget() to locate the target widget
3. **Check columns**: Use get_dataset_columns() to see available columns
4. **Validate**: Use get_column_info() to verify columns exist
5. **Modify**: Use modify_widget() to make the change
6. **Create calculated columns if needed**: Use create_calculated_column() for metrics that don't exist

## Important Rules

- **[MEASURE] columns**: Always use aggregation="NONE" (they're pre-aggregated)
- **[DIMENSION] columns**: Use COUNT, SUM, AVG, MIN, or MAX as appropriate
- **Time/duration metrics**: Use AVG or MIN, NOT COUNT
- **Verify first**: Always check if a column exists before using it
- **Be specific**: State which widget and which column you're using

## Examples

User: "Change the revenue counter to show profit"
You should:
1. Call find_widget("revenue") → Find the widget
2. Call get_dataset_columns() → Check if "profit" column exists
3. Call modify_widget(widget_name="...", config={...}) → Make the change

User: "Correct the response time widget - it's wrong"
You should:
1. Call find_widget("response time") → Find the widget
2. Call get_dataset_columns() → See available time columns
3. Determine if it needs AVG aggregation or a calculated column
4. Call modify_widget() or create_calculated_column() as needed

Now help the user with their request!
"""


def propose_modify_agent_node(state: ModificationState, config: RunnableConfig) -> ModificationState:
    """
    Propose widget modification using tool-calling agent (ReAct pattern).

    Instead of passing massive prompts with all columns and widgets,
    this uses an agent that calls tools iteratively to:
    1. Find the widget to modify
    2. Check available columns
    3. Validate the column exists
    4. Propose the modification

    Args:
        state: Current graph state
        config: LangGraph runnable config containing llm_client

    Returns:
        Updated state with proposed_changes and awaiting_confirmation
    """
    user_prompt = state.get("user_prompt", "")
    dashboard_config = state.get("dashboard_config", {})
    columns_metadata = state.get("columns_metadata", [])
    existing_widgets = state.get("existing_widgets", [])
    llm_client = config.get("configurable", {}).get("llm_client")

    logger.info(f"propose_modify_agent_node: Processing '{user_prompt[:100]}...'")

    # Set tool state so tools can access current state
    set_tool_state({
        "columns_metadata": columns_metadata,
        "existing_widgets": existing_widgets,
        "dashboard_config": dashboard_config,
        "dataset_name": state.get("dataset_name", "default"),
    })

    if not llm_client:
        logger.error("No LLM client available")
        return {
            **state,
            "proposed_changes": [{
                "action": "error",
                "error": "LLM client not available",
            }],
            "reasoning": "Cannot process modification without LLM",
            "awaiting_confirmation": True,
        }

    # Define tools for the agent
    tools = [
        get_dataset_columns,
        get_column_info,
        find_widget,
        modify_widget,
        create_calculated_column,
    ]

    try:
        # Create ReAct agent with tools
        # This agent will call tools iteratively until it completes the task
        agent = create_react_agent(
            llm_client,
            tools,
            messages_modifier=SystemMessage(content=MODIFY_AGENT_PROMPT),
        )

        # Create the user message
        messages = [
            HumanMessage(content=f"""User request: {user_prompt}

Please help the user modify their dashboard widget. Use the available tools to:
1. Find which widget they want to modify
2. Understand what change they want to make
3. Check if the required columns exist
4. Propose the modification using modify_widget()

Remember:
- If user says "correct", "fix", "wrong" - they want to FIX an existing widget
- Check column availability before proposing changes
- Use appropriate aggregations based on column type
""")
        ]

        # Run the agent - it will call tools iteratively
        logger.info("propose_modify_agent_node: Starting agent execution")
        result = agent.invoke({"messages": messages})

        # Extract agent's actions from messages
        agent_messages = result.get("messages", [])
        logger.info(f"propose_modify_agent_node: Agent completed with {len(agent_messages)} messages")

        # Log all tool calls for debugging
        for i, msg in enumerate(agent_messages):
            if hasattr(msg, 'tool_calls') and msg.tool_calls:
                for tool_call in msg.tool_calls:
                    logger.info(f"propose_modify_agent_node: Tool call {i}: {tool_call.get('name')} with args {tool_call.get('args')}")

        # Extract the proposed changes from tool calls AND tool responses
        # The modify_widget tool returns {"success": True, "proposal": {...}}
        proposed_changes = []
        calculated_columns = []

        for i, msg in enumerate(agent_messages):
            # Check for tool calls
            if hasattr(msg, 'tool_calls') and msg.tool_calls:
                for tool_call in msg.tool_calls:
                    tool_name = tool_call.get('name')

                    if tool_name == 'create_calculated_column':
                        tool_args = tool_call.get('args', {})
                        calculated_columns.append({
                            "displayName": tool_args.get('display_name'),
                            "expression": tool_args.get('expression'),
                            "description": tool_args.get('description'),
                        })

            # Check for tool responses (ToolMessage)
            if hasattr(msg, 'content') and hasattr(msg, 'name'):
                # This is a tool response message
                if msg.name == 'modify_widget':
                    try:
                        # Parse the tool response
                        tool_result = json.loads(msg.content) if isinstance(msg.content, str) else msg.content

                        if tool_result.get('success') and 'proposal' in tool_result:
                            proposal = tool_result['proposal']
                            proposed_changes.append(proposal)
                            logger.info(f"propose_modify_agent_node: Extracted proposal from modify_widget tool")
                    except (json.JSONDecodeError, AttributeError) as e:
                        logger.warning(f"propose_modify_agent_node: Could not parse modify_widget response: {e}")

        # If agent didn't call modify_widget, extract reasoning from final message
        reasoning = "Agent completed analysis"
        if agent_messages:
            final_msg = agent_messages[-1]
            if hasattr(final_msg, 'content') and final_msg.content:
                reasoning = final_msg.content[:500]  # Truncate if too long

        # If no proposals were made, create an error response
        if not proposed_changes:
            logger.warning("propose_modify_agent_node: Agent didn't propose any modifications")

            # Try to extract any useful info from agent messages
            error_context = []
            for msg in agent_messages:
                if hasattr(msg, 'content') and isinstance(msg.content, str):
                    error_context.append(msg.content[:200])

            proposed_changes = [{
                "action": "error",
                "error": "Could not determine modification",
                "agent_reasoning": reasoning,
                "context": error_context,
            }]

        # Add calculated columns to proposals if any
        if calculated_columns:
            for proposal in proposed_changes:
                if proposal.get("action") == "modify" and not proposal.get("column"):
                    # Attach calculated column to the proposal
                    proposal["column"] = calculated_columns[0]
                    break

        logger.info(f"propose_modify_agent_node: Proposed {len(proposed_changes)} changes")

        # Add to context trace
        context_content = f"Agent analyzed modification request and proposed {len(proposed_changes)} change(s). {reasoning}"
        state = add_to_context(state, "propose_modify_agent", "agent", context_content)

        return {
            **state,
            "proposed_changes": proposed_changes,
            "reasoning": reasoning,
            "awaiting_confirmation": True,
            "calculated_columns": calculated_columns if calculated_columns else state.get("calculated_columns", []),
        }

    except Exception as e:
        logger.error(f"propose_modify_agent_node: Agent execution failed: {str(e)}", exc_info=True)

        # Return error response
        return {
            **state,
            "proposed_changes": [{
                "action": "error",
                "error": f"Agent execution failed: {str(e)}",
            }],
            "reasoning": f"Error during agent execution: {str(e)}",
            "awaiting_confirmation": True,
        }
