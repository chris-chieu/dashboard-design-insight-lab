"""
Text Widget Module

Creates text/markdown widgets for dashboards with customizable content.
"""

import uuid
from typing import Dict, List, Optional, Union


def create_text_widget(
    text_lines: Union[str, List[str]],
    position: Dict[str, int],
    dataset_name: str,
    title: Optional[str] = None
) -> Dict:
    """
    Create a text widget configuration for displaying text content
    
    Args:
        text_lines: List of text lines to display (or single string that will be split)
        position: Dict with x, y, width, height for widget placement
        dataset_name: Name of the dataset (not used for text widgets but kept for consistency)
        title: Optional title for the text widget (can be used as first line)
    
    Returns:
        Dict containing the complete widget configuration
    """
    # Handle different input types for text_lines
    if isinstance(text_lines, str):
        # If single string, split by newlines
        lines = text_lines.split('\n')
    elif isinstance(text_lines, list):
        lines = text_lines
    else:
        lines = [str(text_lines)]
    
    # If title is provided, add it as the first line with markdown formatting
    if title:
        lines = [f"## {title}"] + lines
    
    widget_config = {
        "widget": {
            "name": str(uuid.uuid4().hex[:8]),
            "multilineTextboxSpec": {
                "lines": lines
            }
        },
        "position": position
    }
    
    return widget_config


def create_spacer_widget(
    position: Dict[str, int],
    height: int = 1
) -> Dict:
    """
    Create an empty text widget to use as visual spacer
    
    Args:
        position: Dict with x, y, width, height for widget placement
        height: Height of the spacer (default 1)
        
    Returns:
        Dict containing the spacer widget configuration
    """
    return {
        "widget": {
            "name": str(uuid.uuid4().hex[:8]),
            "multilineTextboxSpec": {
                "lines": [""]
            }
        },
        "position": {
            **position,
            "height": height
        }
    }


def create_markdown_widget(
    markdown_content: str,
    position: Dict[str, int],
    title: Optional[str] = None
) -> Dict:
    """
    Create a markdown text widget
    
    Args:
        markdown_content: Markdown formatted content
        position: Dict with x, y, width, height for widget placement
        title: Optional title for the widget
        
    Returns:
        Dict containing the markdown widget configuration
    """
    lines = markdown_content.split('\n')
    
    if title:
        lines = [f"## {title}", ""] + lines
    
    widget_config = {
        "widget": {
            "name": str(uuid.uuid4().hex[:8]),
            "multilineTextboxSpec": {
                "lines": lines
            }
        },
        "position": position
    }
    
    return widget_config
