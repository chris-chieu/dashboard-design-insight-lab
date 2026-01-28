import { useState, useMemo } from "react";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Lightbulb,
  Loader2,
  RefreshCw,
  Search,
  X,
} from "lucide-react";

interface MetricInsight {
  widget_title: string;
  metric_description: string;
  calculation_explanation: string;
  business_insight: string;
}

interface MetricsDiscoveryResult {
  dashboard_id: string;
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

export function MetricsDiscoveryPanel({
  open,
  onOpenChange,
  onDiscover,
  result,
  isLoading,
  error,
}: MetricsDiscoveryPanelProps) {
  const [searchTerm, setSearchTerm] = useState("");

  // Filter insights by search term
  const filteredInsights = useMemo(() => {
    if (!result?.insights) return [];
    if (!searchTerm.trim()) return result.insights;
    
    const term = searchTerm.toLowerCase();
    return result.insights.filter(
      (insight) =>
        insight.widget_title.toLowerCase().includes(term) ||
        insight.metric_description.toLowerCase().includes(term) ||
        insight.business_insight.toLowerCase().includes(term)
    );
  }, [result?.insights, searchTerm]);

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="w-[450px] sm:w-[500px] sm:max-w-none flex flex-col p-0">
        <SheetHeader className="px-6 pt-6 pb-4 border-b">
          <SheetTitle className="flex items-center gap-2">
            <Lightbulb className="h-5 w-5" />
            Metrics Discovery
          </SheetTitle>
          <SheetDescription>
            Analyze dashboard widgets and understand the metrics and insights they provide
          </SheetDescription>
        </SheetHeader>

        <div className="flex-1 flex flex-col overflow-hidden">
          {!result && !isLoading && !error ? (
            // Initial state - show discover button
            <div className="flex flex-col items-center justify-center flex-1 py-12 px-6 space-y-4">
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
            <div className="flex flex-col items-center justify-center flex-1 py-12 px-6 space-y-4">
              <Loader2 className="h-12 w-12 animate-spin text-primary" />
              <p className="font-medium">Analyzing Dashboard with AI...</p>
              <p className="text-sm text-muted-foreground text-center">
                Using LLM to examine widgets, SQL queries, and extract metric insights
              </p>
            </div>
          ) : error ? (
            // Error state
            <div className="flex flex-col items-center justify-center flex-1 py-12 px-6 space-y-4">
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
            <>
              {/* Search Bar */}
              <div className="px-6 py-3 border-b">
                <div className="relative">
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                  <Input
                    placeholder="Search metrics by name..."
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    className="pl-9 pr-9"
                  />
                  {searchTerm && (
                    <button
                      onClick={() => setSearchTerm("")}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  )}
                </div>
                {searchTerm && (
                  <p className="text-xs text-muted-foreground mt-2">
                    Found {filteredInsights.length} insight{filteredInsights.length !== 1 ? "s" : ""}
                  </p>
                )}
              </div>

              <ScrollArea className="flex-1 h-0 px-6">
                <div className="space-y-4 py-4">
                  {/* Insights List */}
                  {filteredInsights.length === 0 ? (
                    <div className="text-center py-8 text-muted-foreground">
                      {searchTerm 
                        ? `No insights found matching "${searchTerm}"`
                        : "No insights available for this dashboard."
                      }
                    </div>
                  ) : (
                    filteredInsights.map((insight, index) => (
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

                  {/* Refresh button */}
                  <div className="flex justify-end pb-4">
                    <Button onClick={onDiscover} variant="outline" size="sm">
                      <RefreshCw className="h-4 w-4 mr-2" />
                      Re-analyze
                    </Button>
                  </div>
                </div>
              </ScrollArea>
            </>
          ) : null}
        </div>
      </SheetContent>
    </Sheet>
  );
}
