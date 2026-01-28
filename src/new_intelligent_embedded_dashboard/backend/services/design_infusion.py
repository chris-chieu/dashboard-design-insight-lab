"""
Design Infusion Module

Extracts design elements (colors and fonts) from uploaded images using Vision LLM.
Includes intelligent analysis and iterative refinement capabilities.
"""

import json
from typing import Any, Dict, Optional, Tuple


def extract_design_from_image(contents: str, filename: str, llm_client: Any) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """
    Extract design elements (colors and fonts) from uploaded image using Vision LLM
    
    Args:
        contents: Base64 encoded image data
        filename: Name of uploaded file
        llm_client: OpenAI client instance
        
    Returns:
        tuple: (result_data, design_data)
    """
    if contents is None:
        return {"error": "No image provided"}, None
    
    try:
        import base64
        
        # Handle base64 encoding of uploaded image
        if ',' in contents:
            image_data = contents.split(',')[1]
        else:
            image_data = contents
        
        # Prepare the vision LLM prompt
        vision_prompt = """Analyze this image and extract the following design elements in JSON format:

{
    "canvasBackgroundColor": "#HEXCODE",  // Main background/canvas color
    "widgetBackgroundColor": "#HEXCODE",  // Widget/card background color
    "widgetBorderColor": "#HEXCODE",      // Border color for widgets/cards
    "fontColor": "#HEXCODE",              // Primary text/font color
    "visualizationColors": ["#HEX1", "#HEX2", "#HEX3", "#HEX4", "#HEX5"],  // Array of 5-10 colors used in charts/visualizations
    "fontFamily": "Font Name"             // Primary font family (pick from list below)
}

Please analyze all visual elements including:
- Canvas/page background color (canvasBackgroundColor)
- Widget/card background colors (widgetBackgroundColor)
- Widget/card border colors (widgetBorderColor)
- Text/font colors (fontColor)
- Chart colors, accent colors, data visualization colors (visualizationColors - provide 5-10 colors)
- Font family used for text

For fontFamily, please pick the closest match from these options:
- Arial
- Brush Script MT
- Courier New
- Georgia
- Impact
- Tahoma
- Times New Roman
- Trebuchet MS
- Verdana

CRITICAL RULES FOR VISUALIZATION COLORS:
1. NEVER use white (#FFFFFF) or very light colors (lightness > 90%) as visualization colors if the canvas and widget backgrounds are white!

IMPORTANT: Return ONLY valid JSON without any markdown formatting or code blocks."""

        # Call Vision LLM
        response = llm_client.chat.completions.create(
            model="databricks-claude-sonnet-4",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": vision_prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_data}"}
                        }
                    ]
                }
            ],
            max_tokens=500
        )
        
        # Validate response
        if not response or not hasattr(response, 'choices') or not response.choices:
            raise ValueError("Empty or invalid response from LLM API.")
        
        if not response.choices[0].message or not response.choices[0].message.content:
            raise ValueError("LLM response has no content.")
        
        # Parse the LLM response
        llm_response = response.choices[0].message.content
        
        # Clean up response
        llm_response = llm_response.strip()
        if llm_response.startswith('```'):
            lines = llm_response.split('\n')
            llm_response = '\n'.join(lines[1:-1]) if len(lines) > 2 else llm_response
        
        extracted_data = json.loads(llm_response)
        
        # Build the complete uiSettings structure
        ui_settings = _build_ui_settings(extracted_data)
        
        result = {
            "success": True,
            "extracted_data": extracted_data,
            "ui_settings": ui_settings
        }
        
        return result, ui_settings
        
    except json.JSONDecodeError as e:
        return {"error": f"Failed to parse LLM response: {str(e)}"}, None
        
    except Exception as e:
        return {"error": f"Error analyzing image: {str(e)}"}, None


def generate_design_from_prompt(prompt_text: str, llm_client: Any) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """
    Generate design elements based on text prompt using LLM reasoning
    
    Args:
        prompt_text: User's description of desired design style
        llm_client: OpenAI client instance
        
    Returns:
        tuple: (result_data, design_data)
    """
    if not prompt_text or not prompt_text.strip():
        return {"error": "No prompt provided"}, None
    
    try:
        design_prompt = f"""Based on the following user request, generate a complete design theme for a dashboard.

User Request: "{prompt_text}"

Generate design elements that match the style, mood, and aesthetic described. Think about:
- What colors would represent this style? (background, widgets, text, visualizations)
- What font would match this aesthetic?

Return your design as JSON in this EXACT format:

{{
    "canvasBackgroundColor": "#HEXCODE",
    "widgetBackgroundColor": "#HEXCODE",
    "widgetBorderColor": "#HEXCODE",
    "fontColor": "#HEXCODE",
    "visualizationColors": ["#HEX1", "#HEX2", "#HEX3", "#HEX4", "#HEX5", "#HEX6", "#HEX7", "#HEX8"],
    "fontFamily": "Font Name"
}}

CRITICAL RULES FOR VISUALIZATION COLORS:
1. Colors MUST be clearly distinguishable from each other on charts
2. Avoid colors that are too similar in hue, saturation, or lightness
3. Prefer using DIFFERENT color families (e.g., blue, orange, green, red, purple)
4. NEVER use white (#FFFFFF) or very light colors as visualization colors if the background is white!

For fontFamily, you MUST pick ONE from these options:
- Arial, Brush Script MT, Courier New, Georgia, Impact, Tahoma, Times New Roman, Trebuchet MS, Verdana

IMPORTANT: Return ONLY valid JSON without any markdown formatting or code blocks."""

        # Call LLM
        response = llm_client.chat.completions.create(
            model="databricks-claude-sonnet-4",
            messages=[
                {
                    "role": "user",
                    "content": design_prompt
                }
            ],
            max_tokens=500
        )
        
        llm_response = response.choices[0].message.content
        
        # Clean up response
        llm_response = llm_response.strip()
        if llm_response.startswith('```'):
            lines = llm_response.split('\n')
            llm_response = '\n'.join(lines[1:-1]) if len(lines) > 2 else llm_response
        
        extracted_data = json.loads(llm_response)
        
        # Build the complete uiSettings structure
        ui_settings = _build_ui_settings(extracted_data)
        
        result = {
            "success": True,
            "prompt": prompt_text,
            "extracted_data": extracted_data,
            "ui_settings": ui_settings
        }
        
        return result, ui_settings
        
    except json.JSONDecodeError as e:
        return {"error": f"Failed to parse AI response: {str(e)}"}, None
        
    except Exception as e:
        return {"error": f"Error generating design: {str(e)}"}, None


def analyze_dashboard_layout(dashboard_config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyze the current dashboard configuration to extract layout information.
    
    Args:
        dashboard_config: Dashboard configuration dict (with serialized_dashboard)
        
    Returns:
        dict: Analysis with widget counts, current colors, layout structure
    """
    try:
        # Extract serialized_dashboard if wrapped
        if 'serialized_dashboard' in dashboard_config:
            config = dashboard_config['serialized_dashboard']
            if isinstance(config, str):
                config = json.loads(config)
        else:
            config = dashboard_config
        
        # Extract layout information
        layout = config.get('pages', [{}])[0].get('layout', [])
        
        # Count widget types
        widget_counts = {}
        widget_details = []
        
        for item in layout:
            widget = item.get('widget', {})
            position = item.get('position', {})
            
            # Determine widget type
            widget_type = "Unknown"
            if 'tableSpec' in widget:
                widget_type = "Table"
            elif 'filterSpec' in widget:
                widget_type = "Filter"
            elif 'chartSpec' in widget:
                chart_type = widget['chartSpec'].get('type', 'Unknown')
                widget_type = f"{chart_type.capitalize()} Chart"
            elif 'counterSpec' in widget:
                widget_type = "Counter (KPI)"
            elif 'pivotSpec' in widget:
                widget_type = "Pivot Table"
            elif 'multilineTextboxSpec' in widget:
                widget_type = "Text/Spacer"
            
            # Count
            widget_counts[widget_type] = widget_counts.get(widget_type, 0) + 1
            
            # Store details
            widget_details.append({
                'type': widget_type,
                'position': position,
                'name': widget.get('name', 'N/A')
            })
        
        # Extract current theme if exists
        current_theme = config.get('uiSettings', {}).get('theme', {})
        current_colors = {
            'canvasBackground': current_theme.get('canvasBackgroundColor', {}).get('light', '#FAFAFB'),
            'widgetBackground': current_theme.get('widgetBackgroundColor', {}).get('light', '#FFFFFF'),
            'widgetBorder': current_theme.get('widgetBorderColor', {}).get('light', '#E0E0E0'),
            'fontColor': current_theme.get('fontColor', {}).get('light', '#11171C'),
            'visualizationColors': current_theme.get('visualizationColors', []),
            'fontFamily': current_theme.get('fontFamily', 'Arial')
        }
        
        # Calculate layout metrics
        max_y = max([item.get('position', {}).get('y', 0) + item.get('position', {}).get('height', 0) for item in layout]) if layout else 0
        max_x = max([item.get('position', {}).get('x', 0) + item.get('position', {}).get('width', 0) for item in layout]) if layout else 0
        
        analysis = {
            'total_widgets': len(layout),
            'widget_counts': widget_counts,
            'widget_details': widget_details,
            'current_colors': current_colors,
            'layout_dimensions': {
                'max_y': max_y,
                'max_x': max_x,
                'estimated_rows': max_y // 2
            },
            'has_filters': 'Filter' in widget_counts,
            'has_kpis': 'Counter (KPI)' in widget_counts,
            'has_charts': any('Chart' in wtype for wtype in widget_counts.keys()),
            'has_tables': 'Table' in widget_counts or 'Pivot Table' in widget_counts
        }
        
        return analysis
        
    except Exception as e:
        return {
            'error': str(e),
            'total_widgets': 0,
            'widget_counts': {},
            'current_colors': {}
        }


def generate_design_with_analysis(
    prompt_text: str,
    dashboard_config: Dict[str, Any],
    llm_client: Any
) -> Tuple[Dict[str, Any], Dict[str, Any], Optional[Dict[str, Any]], Optional[str], Optional[str]]:
    """
    Generate design with AI reasoning based on dashboard analysis and user prompt.
    
    Args:
        prompt_text: User's design description
        dashboard_config: Current dashboard configuration
        llm_client: OpenAI client instance
        
    Returns:
        tuple: (analysis_data, reasoning_data, design_data, analysis_text, reasoning_text)
    """
    if not prompt_text or not prompt_text.strip():
        return {"error": "No prompt provided"}, {}, None, None, None
    
    try:
        # Step 1: Analyze current dashboard
        analysis = analyze_dashboard_layout(dashboard_config)
        
        # Create analysis text for LLM
        analysis_text = f"""Dashboard Structure Analysis:
- Total widgets: {analysis['total_widgets']}
- Widget types: {', '.join([f'{k} ({v})' for k, v in analysis.get('widget_counts', {}).items()])}
- Current colors: Canvas {analysis['current_colors'].get('canvasBackground')}, Widgets {analysis['current_colors'].get('widgetBackground')}, Font {analysis['current_colors'].get('fontColor')}
- Current font: {analysis['current_colors'].get('fontFamily')}
- Layout: ~{analysis['layout_dimensions'].get('estimated_rows', 0)} rows with {'filters, ' if analysis.get('has_filters') else ''}{'KPIs, ' if analysis.get('has_kpis') else ''}{'charts, ' if analysis.get('has_charts') else ''}{'tables' if analysis.get('has_tables') else ''}"""
        
        # Step 2: Generate design with reasoning
        reasoning_prompt = f"""You are an expert dashboard designer. You have analyzed the current dashboard and received a design request from the user.

CURRENT DASHBOARD ANALYSIS:
{analysis_text}

USER'S DESIGN REQUEST:
"{prompt_text}"

Your task is to create a new design that fulfills the user's request.

Please provide your response in JSON format:

{{
    "summary": "Brief before/after comparison showing what will change",
    "current_style_feedback": "Brief evaluation of the current design",
    "reasoning": "Explain what you're changing and why",
    "design": {{
        "canvasBackgroundColor": "#HEXCODE",
        "widgetBackgroundColor": "#HEXCODE",
        "widgetBorderColor": "#HEXCODE",
        "fontColor": "#HEXCODE",
        "visualizationColors": ["#HEX1", "#HEX2", ... 30 colors total],
        "fontFamily": "Font Name"
    }}
}}

CRITICAL RULES:
1. visualizationColors MUST contain EXACTLY 30 colors
2. Colors MUST be clearly distinguishable
3. NEVER use white or very light colors for visualizations if background is white
4. Ensure high contrast between text and background
5. Font family MUST be one of: Arial, Brush Script MT, Courier New, Georgia, Impact, Tahoma, Times New Roman, Trebuchet MS, Verdana

IMPORTANT: Return ONLY valid JSON without markdown formatting."""

        response = llm_client.chat.completions.create(
            model="databricks-claude-sonnet-4",
            messages=[
                {
                    "role": "user",
                    "content": reasoning_prompt
                }
            ],
            max_tokens=1000
        )
        
        llm_response = response.choices[0].message.content.strip()
        
        if llm_response.startswith('```'):
            lines = llm_response.split('\n')
            llm_response = '\n'.join(lines[1:-1]) if len(lines) > 2 else llm_response
        
        response_data = json.loads(llm_response)
        summary_text = response_data.get('summary', 'No summary provided')
        current_style_feedback = response_data.get('current_style_feedback', 'No feedback provided')
        reasoning_text = response_data.get('reasoning', 'No reasoning provided')
        design_data = response_data.get('design', {})
        
        ui_settings = _build_ui_settings(design_data)
        
        reasoning_data = {
            "summary": summary_text,
            "current_style_feedback": current_style_feedback,
            "reasoning": reasoning_text,
            "design": design_data
        }
        
        return analysis, reasoning_data, ui_settings, analysis_text, reasoning_text
        
    except json.JSONDecodeError as e:
        return {"error": f"Failed to parse AI response: {str(e)}"}, {}, None, None, None
        
    except Exception as e:
        return {"error": f"Error during design generation: {str(e)}"}, {}, None, None, None


def refine_design_from_feedback(
    original_prompt: str,
    feedback_prompt: str,
    previous_reasoning: str,
    previous_design: Dict[str, Any],
    dashboard_config: Dict[str, Any],
    llm_client: Any
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]], Optional[str]]:
    """
    Refine the design based on user feedback.
    
    Args:
        original_prompt: Original user design request
        feedback_prompt: User's refinement feedback
        previous_reasoning: Previous AI reasoning
        previous_design: Previous design specification (dict)
        dashboard_config: Current dashboard configuration
        llm_client: OpenAI client instance
        
    Returns:
        tuple: (reasoning_data, design_data, reasoning_text)
    """
    if not feedback_prompt or not feedback_prompt.strip():
        return {"error": "No feedback provided"}, None, None
    
    try:
        analysis = analyze_dashboard_layout(dashboard_config)
        analysis_text = f"""Dashboard: {analysis['total_widgets']} widgets with {', '.join([f'{k} ({v})' for k, v in analysis.get('widget_counts', {}).items()])}"""
        
        refinement_prompt = f"""You are an expert dashboard designer. You previously created a design, and the user has provided feedback.

DASHBOARD CONTEXT:
{analysis_text}

ORIGINAL USER REQUEST:
"{original_prompt}"

YOUR PREVIOUS REASONING:
{previous_reasoning}

YOUR PREVIOUS DESIGN:
{json.dumps(previous_design, indent=2)}

USER'S REFINEMENT FEEDBACK:
"{feedback_prompt}"

Based on the user's feedback, refine your design. Explain what you're changing and why.

Return your response in this EXACT JSON format:

{{
    "summary": "Brief before/after comparison showing what changed based on feedback",
    "current_style_feedback": "Brief evaluation of your previous design",
    "reasoning": "Explain what feedback you received and what you're changing",
    "design": {{
        "canvasBackgroundColor": "#HEXCODE",
        "widgetBackgroundColor": "#HEXCODE",
        "widgetBorderColor": "#HEXCODE",
        "fontColor": "#HEXCODE",
        "visualizationColors": ["#HEX1", "#HEX2", ... 30 colors total],
        "fontFamily": "Font Name"
    }}
}}

IMPORTANT: Return ONLY valid JSON without markdown formatting."""

        response = llm_client.chat.completions.create(
            model="databricks-claude-sonnet-4",
            messages=[
                {
                    "role": "user",
                    "content": refinement_prompt
                }
            ],
            max_tokens=1000
        )
        
        llm_response = response.choices[0].message.content.strip()
        
        if llm_response.startswith('```'):
            lines = llm_response.split('\n')
            llm_response = '\n'.join(lines[1:-1]) if len(lines) > 2 else llm_response
        
        response_data = json.loads(llm_response)
        summary_text = response_data.get('summary', 'No summary provided')
        current_style_feedback = response_data.get('current_style_feedback', 'No feedback provided')
        reasoning_text = response_data.get('reasoning', 'No reasoning provided')
        design_data = response_data.get('design', {})
        
        ui_settings = _build_ui_settings(design_data)
        
        reasoning_data = {
            "summary": summary_text,
            "current_style_feedback": current_style_feedback,
            "reasoning": reasoning_text,
            "design": design_data,
            "feedback": feedback_prompt
        }
        
        return reasoning_data, ui_settings, reasoning_text
        
    except json.JSONDecodeError as e:
        return {"error": f"Failed to parse AI response: {str(e)}"}, None, None
        
    except Exception as e:
        return {"error": f"Error during design refinement: {str(e)}"}, None, None


def _build_ui_settings(extracted_data: Dict[str, Any]) -> Dict[str, Any]:
    """Build the complete uiSettings structure from extracted design data"""
    return {
        "uiSettings": {
            "theme": {
                "canvasBackgroundColor": {
                    "light": extracted_data.get('canvasBackgroundColor', '#FAFAFB'),
                    "dark": "#1F272D"
                },
                "widgetBackgroundColor": {
                    "light": extracted_data.get('widgetBackgroundColor', '#FFFFFF'),
                    "dark": "#11171C"
                },
                "widgetBorderColor": {
                    "light": extracted_data.get('widgetBorderColor', '#E0E0E0')
                },
                "fontColor": {
                    "light": extracted_data.get('fontColor', '#11171C'),
                    "dark": "#E8ECF0"
                },
                "selectionColor": {
                    "light": "#2272B4",
                    "dark": "#8ACAFF"
                },
                "visualizationColors": extracted_data.get('visualizationColors', [
                    "#077A9D", "#FFAB00", "#00A972", "#FF3621", "#8BCAE7",
                    "#AB4057", "#99DDB4", "#FCA4A1", "#919191", "#BF7080"
                ]),
                "widgetHeaderAlignment": "LEFT",
                "fontFamily": extracted_data.get('fontFamily', 'Times New Roman')
            },
            "genieSpace": {
                "isEnabled": False,
                "enablementMode": "DISABLED"
            },
            "applyModeEnabled": False
        }
    }
