"""
Metrics Discovery Module

Handles analyzing dashboard metrics and providing explanations
of how each metric is calculated using LLM.
"""

import json
from typing import Any, Dict, List, Optional, Tuple


def analyze_dashboard_metrics(
    dashboard_config: Dict[str, Any],
    llm_client: Any
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Analyze dashboard widgets and explain how each metric is calculated.
    
    Args:
        dashboard_config: Dashboard configuration dictionary
        llm_client: OpenAI LLM client
        
    Returns:
        tuple: (analysis_result, analysis_text)
    """
    try:
        # Extract serialized dashboard
        if isinstance(dashboard_config, dict):
            if 'serialized_dashboard' in dashboard_config:
                serialized = dashboard_config['serialized_dashboard']
            else:
                serialized = dashboard_config
        else:
            serialized = dashboard_config
        
        # Ensure serialized is a dict
        if isinstance(serialized, str):
            serialized = json.loads(serialized)
        
        # Extract all pages and datasets
        pages = serialized.get('pages', [])
        datasets = serialized.get('datasets', [])
        
        # Build analysis prompt
        widget_summaries = []
        
        for page_idx, page in enumerate(pages):
            page_name = page.get('displayName', f'Page {page_idx + 1}')
            layouts = page.get('layout', [])
            
            for widget_idx, layout in enumerate(layouts):
                widget = layout.get('widget', {})
                position = layout.get('position', {})
                
                # Extract the queries array
                widget_queries = widget.get('queries', [])
                query_fields = []
                for query in widget_queries:
                    query_def = query.get('query', {})
                    fields = query_def.get('fields', [])
                    for field in fields:
                        query_fields.append({
                            'name': field.get('name'),
                            'expression': field.get('expression')
                        })
                
                # Extract widget spec
                widget_spec = widget.get('spec', {})
                widget_type_raw = widget_spec.get('widgetType', 'unknown')
                frame = widget_spec.get('frame', {})
                encodings = widget_spec.get('encodings', {})
                
                widget_title = frame.get('title', f'{widget_type_raw} Widget')
                
                # Determine widget type and extract key information
                if widget_type_raw == 'counter':
                    widget_type = 'Counter (KPI)'
                    value_field = encodings.get('value', {}).get('fieldName')
                    widget_config = {
                        'value_field': value_field,
                        'query_fields': query_fields,
                        'label': widget_title
                    }
                    
                elif widget_type_raw in ['bar', 'line', 'area', 'scatter']:
                    widget_type = f'{widget_type_raw.title()} Chart'
                    x_field = encodings.get('x', {}).get('fieldName')
                    y_field = encodings.get('y', {}).get('fieldName')
                    color_field = encodings.get('color', {}).get('fieldName')
                    
                    widget_config = {
                        'x_field': x_field,
                        'y_field': y_field,
                        'color_field': color_field,
                        'query_fields': query_fields,
                        'encodings': encodings
                    }
                    
                elif widget_type_raw == 'table':
                    widget_type = 'Table'
                    widget_config = {
                        'query_fields': query_fields
                    }
                    
                elif widget_type_raw == 'filter':
                    widget_type = 'Filter'
                    widget_config = {
                        'query_fields': query_fields
                    }
                    
                else:
                    widget_name = widget.get('name', f'Widget {widget_idx + 1}')
                    widget_type = f'{widget_type_raw} Widget' if widget_type_raw != 'unknown' else 'Unknown Widget'
                    widget_config = {
                        'query_fields': query_fields
                    }
                
                widget_info = {
                    'title': widget_title,
                    'page': page_name,
                    'type': widget_type,
                    'config': widget_config
                }
                    
                widget_summaries.append(widget_info)
        
        # Check if no widgets found
        if len(widget_summaries) == 0:
            return {
                "error": "No widgets found in this dashboard",
                "pages_count": len(pages),
                "datasets_count": len(datasets)
            }, None
        
        # Extract dataset queries
        dataset_queries = []
        for dataset_idx, dataset in enumerate(datasets):
            dataset_name = dataset.get('displayName', dataset.get('name', f'Dataset {dataset_idx}'))
            query_lines = dataset.get('queryLines', [])
            query = ''.join(query_lines) if query_lines else dataset.get('query', '')
            
            dataset_queries.append({
                'index': dataset_idx,
                'name': dataset_name,
                'query': query
            })
        
        # Build LLM prompt
        prompt = _build_metrics_prompt(widget_summaries, dataset_queries)

        # Call LLM
        response = llm_client.chat.completions.create(
            model="databricks-claude-sonnet-4",
            messages=[
                {"role": "system", "content": "You are a data analyst expert who explains dashboard metrics in clear, business-friendly language."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=4000
        )
        
        analysis_text = response.choices[0].message.content
        
        result = {
            "success": True,
            "widgets_analyzed": len(widget_summaries),
            "datasets_count": len(datasets),
            "widget_summaries": widget_summaries,
            "analysis": analysis_text
        }
        
        return result, analysis_text
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {
            "error": f"Error analyzing metrics: {str(e)}"
        }, None


def _build_metrics_prompt(widget_summaries: List[Dict], dataset_queries: List[Dict]) -> str:
    """Build the LLM prompt for metrics analysis"""
    prompt = """You are a data analyst expert. Analyze these dashboard widgets and explain what each metric measures and how it is calculated.

**SQL Queries Available:**
"""
    
    for ds in dataset_queries:
        prompt += f"\n**Query {ds['index']}:**\n```sql\n{ds['query']}\n```\n"
    
    prompt += f"\n\n**Dashboard Widgets ({len(widget_summaries)} total):**\n"
    
    for idx, widget in enumerate(widget_summaries, 1):
        prompt += f"\n{idx}. **{widget['title']}** ({widget['type']})\n"
        
        query_fields = widget['config'].get('query_fields', [])
        if query_fields:
            prompt += "   **Calculations:**\n"
            for field in query_fields:
                field_name = field.get('name', 'N/A')
                field_expr = field.get('expression', 'N/A')
                prompt += f"   - `{field_name}` = {field_expr}\n"
        
        if widget['type'] == 'Counter (KPI)':
            value_field = widget['config'].get('value_field')
            if value_field:
                prompt += f"   **Displays:** {value_field}\n"
                
        elif 'Chart' in widget['type']:
            x_field = widget['config'].get('x_field')
            y_field = widget['config'].get('y_field')
            color_field = widget['config'].get('color_field')
            
            if x_field or y_field:
                prompt += "   **Axes:**\n"
                if y_field:
                    prompt += f"   - Y-axis: {y_field}\n"
                if x_field:
                    prompt += f"   - X-axis: {x_field}\n"
                if color_field:
                    prompt += f"   - Color by: {color_field}\n"
        
        prompt += "\n"
    
    prompt += """

**Your Task:**
For each widget above, provide a concise explanation using the **SQL expressions provided in "Calculations"**.

**Format (IMPORTANT - follow exactly):**
### [Widget Title]
**Metric:** [What is being measured - use the field names and expressions]

**Calculation:** [Explain the SQL expression in business terms - e.g., "SUM(amount)" = total of all transaction amounts]

**Business Insight:** [One sentence on what users learn from this metric]

---

**Guidelines:**
- Use the actual SQL expressions to explain what's calculated
- Translate technical expressions to business language (SUM = total, COUNT = number of, AVG = average)
- Reference the base SQL query to explain what data is being aggregated
- Keep each section on a NEW LINE with a blank line between sections
- Be concise (3-4 sentences per widget max)
- Skip filters/tables - focus only on metrics (Counters and Charts)"""

    return prompt


def filter_metrics_by_search(full_analysis: str, search_term: str) -> str:
    """
    Filter metrics display based on search term.
    
    Args:
        full_analysis: Full metrics analysis text
        search_term: Search term to filter by
        
    Returns:
        Filtered analysis text
    """
    if not full_analysis:
        return ""
    
    if not search_term or not search_term.strip():
        return full_analysis
    
    search_term_lower = search_term.lower().strip()
    
    # Split analysis into sections (by "###" which is the widget title marker)
    sections = full_analysis.split('###')
    
    # Keep intro text (before first ###)
    filtered_sections = []
    if sections[0].strip():
        filtered_sections.append(sections[0])
    
    # Filter widget sections
    matching_sections = []
    for section in sections[1:]:
        if not section.strip():
            continue
        # Extract the title (first line after ###)
        lines = section.split('\n', 1)
        title = lines[0] if lines else ''
        
        # Check if search term is in the title
        if search_term_lower in title.lower():
            matching_sections.append('###' + section)
    
    if not matching_sections:
        return f"No metrics found matching '{search_term}'"
    
    # Combine filtered sections
    return '\n\n'.join(matching_sections)
