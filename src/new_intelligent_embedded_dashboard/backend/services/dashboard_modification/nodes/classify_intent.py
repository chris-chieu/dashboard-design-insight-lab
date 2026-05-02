"""
Classify Intent Node

Analyzes user request and classifies the intent type.
"""

import json
import re
from typing import Dict, Any, Optional

from langchain_core.runnables import RunnableConfig

from ..schemas.state_schema import ModificationState
from ..state import add_to_context, format_context_for_llm
from ..prompts.system_prompt import INTENT_CLASSIFICATION_PROMPT


def _extract_json_from_response(response_text: str) -> Optional[Dict[str, Any]]:
    """Extract JSON from LLM response."""
    if not response_text:
        return None
    
    # Try direct parsing
    try:
        return json.loads(response_text)
    except json.JSONDecodeError:
        pass
    
    # Try to extract from code blocks
    code_block_pattern = r'```(?:json)?\s*([\s\S]*?)```'
    matches = re.findall(code_block_pattern, response_text)
    for match in matches:
        try:
            return json.loads(match.strip())
        except json.JSONDecodeError:
            continue
    
    # Try to find JSON object directly
    try:
        start_idx = response_text.find('{')
        if start_idx >= 0:
            brace_count = 0
            for i, char in enumerate(response_text[start_idx:], start=start_idx):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        return json.loads(response_text[start_idx:i+1])
    except json.JSONDecodeError:
        pass
    
    return None


def _classify_intent_simple(user_prompt: str) -> Dict[str, Any]:
    """
    Simple rule-based intent classification as fallback.

    IMPORTANT: Order matters! Check more specific intents first.
    """
    prompt_lower = user_prompt.lower()

    # PRIORITY 1: Check for modify keywords FIRST (most specific)
    # "correct", "fix", "wrong" indicate fixing existing widgets
    modify_keywords = ["change", "modify", "update", "replace", "rename", "switch", "use different", "correct", "fix", "wrong", "incorrect", "broken"]
    if any(kw in prompt_lower for kw in modify_keywords):
        # Special case: if user says "add" + modify keyword, it might be ambiguous
        # But if they say "correct"/"fix"/"wrong", it's definitely modify
        priority_modify = ["correct", "fix", "wrong", "incorrect", "broken"]
        if any(kw in prompt_lower for kw in priority_modify):
            return {
                "intent": "modify",
                "audience": "general",
                "reasoning": "Detected widget correction/fix request",
            }
        # For other modify keywords, check if "add" is also present
        add_keywords = ["add", "create", "new", "include", "insert"]
        if not any(kw in prompt_lower for kw in add_keywords):
            return {
                "intent": "modify",
                "audience": "general",
                "reasoning": "Detected widget modification request",
            }

    # PRIORITY 2: Check for reposition keywords (specific type of modify)
    reposition_keywords = ["move", "reposition", "position", "relocate", "put at", "place at", "top left", "top right", "bottom left", "bottom right"]
    if any(kw in prompt_lower for kw in reposition_keywords):
        return {
            "intent": "modify",
            "audience": "general",
            "reasoning": "Detected widget repositioning request",
        }

    # PRIORITY 3: Check for remove keywords
    remove_keywords = ["remove", "delete", "get rid of", "drop"]
    if any(kw in prompt_lower for kw in remove_keywords):
        return {
            "intent": "remove",
            "audience": "general",
            "reasoning": "Detected widget removal request",
        }

    # PRIORITY 4: Check for add keywords
    add_keywords = ["add", "create", "new", "include", "insert"]
    if any(kw in prompt_lower for kw in add_keywords):
        return {
            "intent": "add",
            "audience": "general",
            "reasoning": "Detected widget addition request",
        }

    # PRIORITY 5: Check for improve/auto-complete keywords (most general)
    improve_keywords = ["improve", "complete", "missing", "suggest", "for my meeting", "for leadership", "for cfo", "enhance"]
    if any(kw in prompt_lower for kw in improve_keywords):
        # Detect audience
        audience = "general"
        if any(kw in prompt_lower for kw in ["cfo", "leadership", "board", "executive", "management"]):
            audience = "leadership"
        elif any(kw in prompt_lower for kw in ["analyst", "data team", "technical"]):
            audience = "analysts"
        elif any(kw in prompt_lower for kw in ["operations", "team", "daily", "manager"]):
            audience = "operations"

        return {
            "intent": "improve",
            "audience": audience,
            "reasoning": f"Detected improvement request with audience: {audience}",
        }

    # Default to add
    return {
        "intent": "add",
        "audience": "general",
        "reasoning": "Defaulting to add intent",
    }


def classify_intent_node(state: ModificationState, config: RunnableConfig) -> ModificationState:
    """
    Classify the user's modification intent.
    
    Intents:
    - add: User wants to add specific widgets
    - remove: User wants to remove widgets
    - modify: User wants to change existing widgets
    - improve: Vague request to enhance dashboard
    
    Args:
        state: Current graph state
        config: LangGraph runnable config containing llm_client
        
    Returns:
        Updated state with intent and audience classified
    """
    user_prompt = state.get("user_prompt", "")
    llm_client = config.get("configurable", {}).get("llm_client")
    context = format_context_for_llm(state.get("context_trace", []))
    
    # Try LLM classification if client available
    if llm_client:
        try:
            prompt = INTENT_CLASSIFICATION_PROMPT.format(
                user_prompt=user_prompt,
                context=context,
            )
            
            response = llm_client.chat.completions.create(
                model="databricks-claude-sonnet-4",
                messages=[
                    {"role": "user", "content": prompt}
                ],
                max_tokens=500,
            )
            
            if response and response.choices:
                response_text = response.choices[0].message.content
                result = _extract_json_from_response(response_text)
                
                if result:
                    intent = result.get("intent", "add")
                    audience = result.get("audience", "general")
                    reasoning = result.get("reasoning", "Intent classified by LLM")
                    
                    # Add to context
                    context_content = f"Intent: {intent}. {reasoning}"
                    if intent == "improve":
                        context_content += f" Target audience: {audience}."
                    
                    state = add_to_context(state, "classify_intent", "llm", context_content)
                    
                    return {
                        **state,
                        "intent": intent,
                        "audience": audience if intent == "improve" else None,
                    }
        
        except Exception as e:
            # Fall through to simple classification
            pass
    
    # Fallback to simple rule-based classification
    result = _classify_intent_simple(user_prompt)
    intent = result["intent"]
    audience = result.get("audience", "general")
    reasoning = result["reasoning"]
    
    context_content = f"Intent: {intent}. {reasoning}"
    if intent == "improve":
        context_content += f" Target audience: {audience}."
    
    state = add_to_context(state, "classify_intent", "system", context_content)
    
    return {
        **state,
        "intent": intent,
        "audience": audience if intent == "improve" else None,
    }
