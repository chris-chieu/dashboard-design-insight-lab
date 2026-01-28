import { useState } from "react";
import { Card, CardContent, CardHeader, CardTitle, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Brain,
  CheckCircle2,
  RefreshCw,
  Loader2,
  Sparkles,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface WidgetSuggestion {
  widget_type: string;
  title?: string;
  reason?: string;
}

interface ReasoningPanelProps {
  reasoning: string;
  widgets?: WidgetSuggestion[];
  summary?: string;
  isLoading?: boolean;
  onConfirm: () => void;
  onRefine: (feedback: string) => void;
  isConfirming?: boolean;
  isRefining?: boolean;
  className?: string;
}

export function ReasoningPanel({
  reasoning,
  widgets,
  summary,
  isLoading,
  onConfirm,
  onRefine,
  isConfirming,
  isRefining,
  className,
}: ReasoningPanelProps) {
  const [showRefineInput, setShowRefineInput] = useState(false);
  const [refineFeedback, setRefineFeedback] = useState("");
  const [isReasoningExpanded, setIsReasoningExpanded] = useState(true);

  const handleRefine = () => {
    if (refineFeedback.trim()) {
      onRefine(refineFeedback);
      setRefineFeedback("");
      setShowRefineInput(false);
    }
  };

  if (isLoading) {
    return (
      <Card className={cn("border-primary/20", className)}>
        <CardContent className="flex flex-col items-center justify-center py-12">
          <div className="relative">
            <Brain className="h-12 w-12 text-primary animate-pulse" />
            <Sparkles className="absolute -top-1 -right-1 h-5 w-5 text-yellow-500 animate-pulse" />
          </div>
          <p className="mt-4 text-lg font-medium">AI is thinking...</p>
          <p className="text-sm text-muted-foreground">
            Analyzing your request and designing the dashboard
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className={cn("border-primary/20", className)}>
      <CardHeader className="pb-4">
        <CardTitle className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-lg">
            <Brain className="h-5 w-5 text-primary" />
            AI Reasoning
          </div>
          {summary && <Badge variant="secondary">{summary}</Badge>}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4 pt-0">
        {/* Reasoning Text */}
        <div className="space-y-2">
          <button
            onClick={() => setIsReasoningExpanded(!isReasoningExpanded)}
            className="flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
          >
            {isReasoningExpanded ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
            Analysis Details
          </button>
          {isReasoningExpanded && (
            <ScrollArea className="h-64 rounded-md border bg-muted/30 p-4">
              <div className="prose prose-sm dark:prose-invert max-w-none">
                <pre className="whitespace-pre-wrap text-sm font-sans leading-relaxed">
                  {reasoning}
                </pre>
              </div>
            </ScrollArea>
          )}
        </div>

        {/* Widget Suggestions */}
        {widgets && widgets.length > 0 && (
          <div className="space-y-2">
            <p className="text-sm font-medium">Proposed Widgets</p>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
              {widgets.map((widget, index) => (
                <div
                  key={index}
                  className="p-2 rounded-md border bg-card text-sm"
                >
                  <p className="font-medium truncate">{widget.title || widget.widget_type}</p>
                  <p className="text-xs text-muted-foreground capitalize">
                    {widget.widget_type.replace("_", " ")}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Refine Input */}
        {showRefineInput && (
          <div className="space-y-2">
            <Textarea
              placeholder="Provide feedback or corrections to refine the design..."
              value={refineFeedback}
              onChange={(e) => setRefineFeedback(e.target.value)}
              rows={3}
              className="resize-none"
            />
            <div className="flex gap-2">
              <Button
                size="sm"
                onClick={handleRefine}
                disabled={!refineFeedback.trim() || isRefining}
              >
                {isRefining && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                Send Feedback
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setShowRefineInput(false);
                  setRefineFeedback("");
                }}
              >
                Cancel
              </Button>
            </div>
          </div>
        )}
      </CardContent>
      <CardFooter className="flex gap-2 pt-4 border-t">
        <Button onClick={onConfirm} disabled={isConfirming || isRefining} className="flex-1">
          {isConfirming ? (
            <Loader2 className="h-4 w-4 mr-2 animate-spin" />
          ) : (
            <CheckCircle2 className="h-4 w-4 mr-2" />
          )}
          Confirm & Create
        </Button>
        <Button
          variant="outline"
          onClick={() => setShowRefineInput(!showRefineInput)}
          disabled={isConfirming || isRefining}
          className="flex-1"
        >
          <RefreshCw className="h-4 w-4 mr-2" />
          Refine
        </Button>
      </CardFooter>
    </Card>
  );
}
