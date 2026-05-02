import json

from fastapi import APIRouter, Depends, HTTPException, Path
from typing import Annotated

from databricks.sdk import WorkspaceClient

from ..models import (
    MetricsDiscoveryResult,
    WidgetDefinition,
    MetricInsight,
    WidgetType,
)
from ..dependencies import get_obo_ws, get_llm_client
from ..services.metrics_discovery import analyze_dashboard_metrics

router = APIRouter()

_widget_type_map = {
    "counter": WidgetType.COUNTER,
    "bar": WidgetType.BAR_CHART,
    "line": WidgetType.LINE_CHART,
    "pie": WidgetType.PIE_CHART,
    "table": WidgetType.TABLE,
    "filter": WidgetType.FILTER,
    "pivot": WidgetType.PIVOT,
    "text": WidgetType.TEXT,
}


@router.get(
    "/dashboards/{dashboard_id}/metrics-discovery",
    response_model=MetricsDiscoveryResult,
    operation_id="discoverMetrics",
)
def discover_metrics(
    dashboard_id: Annotated[str, Path(description="Dashboard ID")],
    obo_ws: Annotated[WorkspaceClient, Depends(get_obo_ws)],
    llm_client: Annotated[object, Depends(get_llm_client)],
):
    """Analyze dashboard widgets and return metrics insights using LLM"""
    try:
        dashboard = obo_ws.lakeview.get(dashboard_id)
        serialized = json.loads(dashboard.serialized_dashboard) if isinstance(dashboard.serialized_dashboard, str) else dashboard.serialized_dashboard

        pages = serialized.get("pages", [])
        widget_definitions = []
        total_widgets = 0

        for page in pages:
            page_name = page.get("displayName", "Page")
            layout = page.get("layout", [])

            for layout_item in layout:
                widget = layout_item.get("widget", {})
                total_widgets += 1

                spec = widget.get("spec", {})
                widget_type_raw = spec.get("widgetType", "unknown")
                frame = spec.get("frame", {})
                encodings = spec.get("encodings", {})
                widget_type = _widget_type_map.get(widget_type_raw, WidgetType.UNKNOWN)

                widget_def = WidgetDefinition(
                    title=frame.get("title", f"{widget_type_raw} Widget"),
                    widget_type=widget_type,
                    page=page_name,
                    x_field=encodings.get("x", {}).get("fieldName"),
                    y_field=encodings.get("y", {}).get("fieldName"),
                    value_field=encodings.get("value", {}).get("fieldName"),
                    color_field=encodings.get("color", {}).get("fieldName"),
                )
                widget_definitions.append(widget_def)

        analysis_result, analysis_text = analyze_dashboard_metrics(serialized, llm_client)

        insights = _parse_llm_insights(analysis_result, analysis_text)

        if not insights:
            for wd in widget_definitions:
                if wd.widget_type in [WidgetType.COUNTER, WidgetType.BAR_CHART, WidgetType.LINE_CHART, WidgetType.PIE_CHART]:
                    insights.append(MetricInsight(
                        widget_title=wd.title,
                        metric_description=f"Displays {wd.widget_type.value} visualization",
                        calculation_explanation="Based on the configured fields and aggregations",
                        business_insight=f"Provides insights through {wd.widget_type.value} visualization",
                    ))

        return MetricsDiscoveryResult(
            dashboard_id=dashboard_id,
            widget_definitions=widget_definitions,
            insights=insights,
            total_widgets=total_widgets,
            analysis_text=analysis_text,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to analyze metrics: {str(e)}")


def _parse_llm_insights(analysis_result: dict | None, analysis_text: str | None) -> list[MetricInsight]:
    """Parse LLM analysis text into structured MetricInsight objects."""
    insights = []
    if not (analysis_result and analysis_result.get("success") and analysis_text):
        return insights

    sections = analysis_text.split("###")
    for section in sections[1:]:
        if not section.strip():
            continue

        lines = section.strip().split("\n")
        if not lines:
            continue

        widget_title = lines[0].strip()
        metric_desc = ""
        calc_explanation = ""
        business_insight = ""
        current_field = None

        for line in lines[1:]:
            line = line.strip()
            if line.startswith("**Metric:**"):
                current_field = "metric"
                metric_desc = line.replace("**Metric:**", "").strip()
            elif line.startswith("**Calculation:**"):
                current_field = "calc"
                calc_explanation = line.replace("**Calculation:**", "").strip()
            elif line.startswith("**Business Insight:**"):
                current_field = "insight"
                business_insight = line.replace("**Business Insight:**", "").strip()
            elif line and not line.startswith("---"):
                if current_field == "metric" and not metric_desc:
                    metric_desc = line
                elif current_field == "calc" and not calc_explanation:
                    calc_explanation = line
                elif current_field == "insight" and not business_insight:
                    business_insight = line

        if widget_title and (metric_desc or business_insight):
            insights.append(MetricInsight(
                widget_title=widget_title,
                metric_description=metric_desc or "Metric from dashboard widget",
                calculation_explanation=calc_explanation or "Based on configured aggregations",
                business_insight=business_insight or "Provides analytical insights",
            ))

    return insights
