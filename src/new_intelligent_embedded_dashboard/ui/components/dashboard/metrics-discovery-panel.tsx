import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  LineChart,
  BarChart3,
  PieChart,
  Table2,
  Hash,
  Filter,
  Type,
  ChevronDown,
  ChevronRight,
  Lightbulb,
  LayoutGrid,
  Loader2,
  RefreshCw,
} from "lucide-react";
import { cn } from "@/lib/utils";

// Widget type enum matching backend
type WidgetType =
  | "counter"
  | "filter"
  | "table"
  | "bar_chart"
  | "line_chart"
  | "pie_chart"
  | "pivot"
  | "text"
  | "unknown";

interface WidgetDefinition {
  title: string;
  widget_type: WidgetType;
  page?: string;
  x_field?: string;
  y_field?: string;
  value_field?: string;
  color_field?: string;
}

interface MetricInsight {
  widget_title: string;
  metric_description: string;
  calculation_explanation: string;
  business_insight: string;
}

interface MetricsDiscoveryResult {
  dashboard_id: string;
  widget_definitions: WidgetDefinition[];
  insights: MetricInsight[];
  total_widgets: number;
  analysis_text?: string;
}

interface MetricsDiscoveryPanelProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDiscover: () => void;
  result?: MetricsDiscoveryResult;
  isLoading?: boolean;
  error?: string;
}

const widgetTypeIcons: Record<WidgetType, React.ReactNode> = {
  counter: <Hash className="h-4 w-4" />,
  filter: <Filter className="h-4 w-4" />,
  table: <Table2 className="h-4 w-4" />,
  bar_chart: <BarChart3 className="h-4 w-4" />,
  line_chart: <LineChart className="h-4 w-4" />,
  pie_chart: <PieChart className="h-4 w-4" />,
  pivot: <LayoutGrid className="h-4 w-4" />,
  text: <Type className="h-4 w-4" />,
  unknown: <LayoutGrid className="h-4 w-4" />,
};

const widgetTypeLabels: Record<WidgetType, string> = {
  counter: "Counter",
  filter: "Filter",
  table: "Table",
  bar_chart: "Bar Chart",
  line_chart: "Line Chart",
  pie_chart: "Pie Chart",
  pivot: "Pivot Table",
  text: "Text",
  unknown: "Unknown",
};

export function MetricsDiscoveryPanel({
  open,
  onOpenChange,
  onDiscover,
  result,
  isLoading,
  error,
}: MetricsDiscoveryPanelProps) {
  const [expandedWidgets, setExpandedWidgets] = useState<Set<number>>(new Set());

  const toggleWidget = (index: number) => {
    const newExpanded = new Set(expandedWidgets);
    if (newExpanded.has(index)) {
      newExpanded.delete(index);
    } else {
      newExpanded.add(index);
    }
    setExpandedWidgets(newExpanded);
  };

  // Group widgets by page
  const widgetsByPage = result?.widget_definitions.reduce(
    (acc, widget) => {
      const page = widget.page || "Default";
      if (!acc[page]) {
        acc[page] = [];
      }
      acc[page].push(widget);
      return acc;
    },
    {} as Record<string, WidgetDefinition[]>
  );

  // Get insight for a widget by title
  const getInsightForWidget = (title: string) => {
    return result?.insights.find((i) => i.widget_title === title);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl max-h-[85vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Lightbulb className="h-5 w-5" />
            Metrics Discovery
          </DialogTitle>
          <DialogDescription>
            Analyze dashboard widgets and understand the metrics and insights they provide
          </DialogDescription>
        </DialogHeader>

        {!result && !isLoading && !error ? (
          // Initial state - show discover button
          <div className="flex flex-col items-center justify-center py-12 space-y-4">
            <div className="p-4 rounded-full bg-primary/10">
              <Lightbulb className="h-12 w-12 text-primary" />
            </div>
            <div className="text-center space-y-2">
              <p className="font-medium">Discover Dashboard Metrics</p>
              <p className="text-sm text-muted-foreground max-w-md">
                Analyze all widgets in this dashboard to understand what metrics they
                display, how calculations work, and what business insights they provide.
              </p>
            </div>
            <Button onClick={onDiscover} size="lg">
              <Lightbulb className="h-4 w-4 mr-2" />
              Start Discovery
            </Button>
          </div>
        ) : isLoading ? (
          // Loading state
          <div className="flex flex-col items-center justify-center py-12 space-y-4">
            <Loader2 className="h-12 w-12 animate-spin text-primary" />
            <p className="font-medium">Analyzing Dashboard...</p>
            <p className="text-sm text-muted-foreground">
              Examining widgets and extracting metric definitions
            </p>
          </div>
        ) : error ? (
          // Error state
          <div className="flex flex-col items-center justify-center py-12 space-y-4">
            <div className="p-4 rounded-full bg-destructive/10">
              <Lightbulb className="h-12 w-12 text-destructive" />
            </div>
            <p className="font-medium text-destructive">Analysis Failed</p>
            <p className="text-sm text-muted-foreground text-center max-w-md">
              {error}
            </p>
            <Button onClick={onDiscover} variant="outline">
              <RefreshCw className="h-4 w-4 mr-2" />
              Try Again
            </Button>
          </div>
        ) : result ? (
          // Results view
          <ScrollArea className="flex-1 pr-4">
            <div className="space-y-6">
              {/* Summary */}
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-base flex items-center justify-between">
                    <span>Dashboard Overview</span>
                    <Badge variant="secondary">{result.total_widgets} widgets</Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent className="pt-0">
                  <div className="flex gap-4 flex-wrap">
                    {Object.entries(
                      result.widget_definitions.reduce(
                        (acc, w) => {
                          acc[w.widget_type] = (acc[w.widget_type] || 0) + 1;
                          return acc;
                        },
                        {} as Record<WidgetType, number>
                      )
                    ).map(([type, count]) => (
                      <div
                        key={type}
                        className="flex items-center gap-2 text-sm text-muted-foreground"
                      >
                        {widgetTypeIcons[type as WidgetType]}
                        <span>
                          {count} {widgetTypeLabels[type as WidgetType]}
                          {count > 1 ? "s" : ""}
                        </span>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>

              {/* Tabs for Widgets and Insights */}
              <Tabs defaultValue="widgets">
                <TabsList>
                  <TabsTrigger value="widgets">
                    Widgets ({result.widget_definitions.length})
                  </TabsTrigger>
                  <TabsTrigger value="insights">
                    Insights ({result.insights.length})
                  </TabsTrigger>
                  {result.analysis_text && (
                    <TabsTrigger value="analysis">Full Analysis</TabsTrigger>
                  )}
                </TabsList>

                <TabsContent value="widgets" className="space-y-4 mt-4">
                  {widgetsByPage &&
                    Object.entries(widgetsByPage).map(([page, widgets]) => (
                      <div key={page} className="space-y-2">
                        <h4 className="text-sm font-medium text-muted-foreground">
                          {page}
                        </h4>
                        <div className="space-y-2">
                          {widgets.map((widget, index) => {
                            const insight = getInsightForWidget(widget.title);
                            const globalIndex = result.widget_definitions.indexOf(widget);
                            const isExpanded = expandedWidgets.has(globalIndex);

                            return (
                              <Collapsible
                                key={index}
                                open={isExpanded}
                                onOpenChange={() => toggleWidget(globalIndex)}
                              >
                                <CollapsibleTrigger className="w-full">
                                  <div
                                    className={cn(
                                      "flex items-center gap-3 p-3 rounded-lg border bg-card hover:bg-accent/50 transition-colors",
                                      isExpanded && "bg-accent/30"
                                    )}
                                  >
                                    <div className="p-2 rounded bg-muted">
                                      {widgetTypeIcons[widget.widget_type]}
                                    </div>
                                    <div className="flex-1 text-left">
                                      <p className="font-medium text-sm">
                                        {widget.title}
                                      </p>
                                      <p className="text-xs text-muted-foreground">
                                        {widgetTypeLabels[widget.widget_type]}
                                      </p>
                                    </div>
                                    {isExpanded ? (
                                      <ChevronDown className="h-4 w-4 text-muted-foreground" />
                                    ) : (
                                      <ChevronRight className="h-4 w-4 text-muted-foreground" />
                                    )}
                                  </div>
                                </CollapsibleTrigger>
                                <CollapsibleContent>
                                  <div className="mt-2 ml-12 p-3 rounded-lg bg-muted/30 border space-y-2 text-sm">
                                    {widget.x_field && (
                                      <div className="flex gap-2">
                                        <span className="text-muted-foreground">X-axis:</span>
                                        <code className="text-xs bg-muted px-1 rounded">
                                          {widget.x_field}
                                        </code>
                                      </div>
                                    )}
                                    {widget.y_field && (
                                      <div className="flex gap-2">
                                        <span className="text-muted-foreground">Y-axis:</span>
                                        <code className="text-xs bg-muted px-1 rounded">
                                          {widget.y_field}
                                        </code>
                                      </div>
                                    )}
                                    {widget.value_field && (
                                      <div className="flex gap-2">
                                        <span className="text-muted-foreground">Value:</span>
                                        <code className="text-xs bg-muted px-1 rounded">
                                          {widget.value_field}
                                        </code>
                                      </div>
                                    )}
                                    {widget.color_field && (
                                      <div className="flex gap-2">
                                        <span className="text-muted-foreground">Color:</span>
                                        <code className="text-xs bg-muted px-1 rounded">
                                          {widget.color_field}
                                        </code>
                                      </div>
                                    )}
                                    {insight && (
                                      <div className="mt-3 pt-3 border-t space-y-2">
                                        <div className="flex items-center gap-2 text-primary">
                                          <Lightbulb className="h-3.5 w-3.5" />
                                          <span className="text-xs font-medium">
                                            Business Insight
                                          </span>
                                        </div>
                                        <p className="text-muted-foreground">
                                          {insight.business_insight}
                                        </p>
                                      </div>
                                    )}
                                  </div>
                                </CollapsibleContent>
                              </Collapsible>
                            );
                          })}
                        </div>
                      </div>
                    ))}
                </TabsContent>

                <TabsContent value="insights" className="space-y-4 mt-4">
                  {result.insights.length === 0 ? (
                    <div className="text-center py-8 text-muted-foreground">
                      No insights available for this dashboard.
                    </div>
                  ) : (
                    result.insights.map((insight, index) => (
                      <Card key={index}>
                        <CardHeader className="pb-2">
                          <CardTitle className="text-sm font-medium">
                            {insight.widget_title}
                          </CardTitle>
                        </CardHeader>
                        <CardContent className="space-y-3 text-sm">
                          <div>
                            <p className="text-xs text-muted-foreground mb-1">
                              What it measures
                            </p>
                            <p>{insight.metric_description}</p>
                          </div>
                          <div>
                            <p className="text-xs text-muted-foreground mb-1">
                              How it's calculated
                            </p>
                            <p>{insight.calculation_explanation}</p>
                          </div>
                          <div className="p-3 rounded bg-primary/5 border border-primary/20">
                            <div className="flex items-center gap-2 text-primary mb-1">
                              <Lightbulb className="h-3.5 w-3.5" />
                              <span className="text-xs font-medium">Business Insight</span>
                            </div>
                            <p>{insight.business_insight}</p>
                          </div>
                        </CardContent>
                      </Card>
                    ))
                  )}
                </TabsContent>

                {result.analysis_text && (
                  <TabsContent value="analysis" className="mt-4">
                    <div className="rounded-lg border bg-muted/30 p-4">
                      <pre className="whitespace-pre-wrap text-sm font-sans">
                        {result.analysis_text}
                      </pre>
                    </div>
                  </TabsContent>
                )}
              </Tabs>

              {/* Refresh button */}
              <div className="flex justify-end">
                <Button onClick={onDiscover} variant="outline" size="sm">
                  <RefreshCw className="h-4 w-4 mr-2" />
                  Re-analyze
                </Button>
              </div>
            </div>
          </ScrollArea>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
