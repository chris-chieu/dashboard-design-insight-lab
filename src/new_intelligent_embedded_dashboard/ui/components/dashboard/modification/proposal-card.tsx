import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Plus, Minus, RefreshCw, AlertTriangle } from "lucide-react";
import type { WidgetProposal } from "@/types/modification";
import { getWidgetTypeLabel } from "@/types/modification";

interface ProposalCardProps {
  proposal: WidgetProposal;
}

export function ProposalCard({ proposal }: ProposalCardProps) {
  const getActionIcon = () => {
    switch (proposal.action) {
      case "add":
        return <Plus className="h-4 w-4" />;
      case "remove":
        return <Minus className="h-4 w-4" />;
      case "modify":
        return <RefreshCw className="h-4 w-4" />;
      default:
        return null;
    }
  };

  const getActionColor = () => {
    switch (proposal.action) {
      case "add":
        return "bg-green-100 text-green-800 dark:bg-green-900/20 dark:text-green-400";
      case "remove":
        return "bg-red-100 text-red-800 dark:bg-red-900/20 dark:text-red-400";
      case "modify":
        return "bg-blue-100 text-blue-800 dark:bg-blue-900/20 dark:text-blue-400";
      default:
        return "";
    }
  };

  const title = proposal.config?.title as string || proposal.widget_name || "Widget";
  const widgetType = proposal.widget_type ? getWidgetTypeLabel(proposal.widget_type) : "";

  return (
    <div className="rounded-md border bg-background p-3 text-foreground">
      {/* Header */}
      <div className="flex items-center gap-2 mb-2">
        <Badge variant="outline" className={cn("gap-1", getActionColor())}>
          {getActionIcon()}
          <span className="capitalize">{proposal.action}</span>
        </Badge>
        {widgetType && (
          <Badge variant="secondary" className="font-normal">
            {widgetType}
          </Badge>
        )}
      </div>

      {/* Title */}
      <div className="font-medium text-sm mb-1">{title}</div>

      {/* Reason */}
      <div className="text-xs text-muted-foreground">{proposal.reason}</div>

      {/* Config preview for add/modify */}
      {proposal.config && proposal.action !== "remove" && (
        <div className="mt-2 p-2 rounded bg-muted/50 text-xs">
          <div className="grid grid-cols-2 gap-1">
            {Object.entries(proposal.config)
              .filter(([key]) => key !== "title" && key !== "columns")
              .slice(0, 4)
              .map(([key, value]) => (
                <div key={key} className="flex gap-1">
                  <span className="text-muted-foreground capitalize">
                    {key.replace(/_/g, " ")}:
                  </span>
                  <span className="truncate">{String(value)}</span>
                </div>
              ))}
          </div>
        </div>
      )}

      {/* Validation error */}
      {proposal.validation_error && (
        <div className="mt-2 flex items-start gap-2 p-2 rounded bg-destructive/10 text-destructive text-xs">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <div>{proposal.validation_error}</div>
            {proposal.suggestions && proposal.suggestions.length > 0 && (
              <div className="mt-1 text-muted-foreground">
                Did you mean: {proposal.suggestions.join(", ")}?
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
