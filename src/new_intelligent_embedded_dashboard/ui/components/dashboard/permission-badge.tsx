import { Badge } from "@/components/ui/badge";
import { CheckCircle2, XCircle, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

type PermissionStatus = "checking" | "granted" | "denied" | "unknown";

interface PermissionBadgeProps {
  status: PermissionStatus;
  tableName?: string;
  errorMessage?: string;
  className?: string;
}

export function PermissionBadge({
  status,
  tableName,
  errorMessage,
  className,
}: PermissionBadgeProps) {
  const statusConfig = {
    checking: {
      variant: "outline" as const,
      icon: <Loader2 className="h-3.5 w-3.5 animate-spin" />,
      text: "Checking permissions...",
      className: "border-muted-foreground/50 text-muted-foreground",
    },
    granted: {
      variant: "outline" as const,
      icon: <CheckCircle2 className="h-3.5 w-3.5" />,
      text: "Permission granted",
      className: "border-green-500/50 text-green-600 dark:text-green-400 bg-green-500/10",
    },
    denied: {
      variant: "outline" as const,
      icon: <XCircle className="h-3.5 w-3.5" />,
      text: "Permission denied",
      className: "border-destructive/50 text-destructive bg-destructive/10",
    },
    unknown: {
      variant: "outline" as const,
      icon: null,
      text: "Select a table",
      className: "border-muted-foreground/30 text-muted-foreground",
    },
  };

  const config = statusConfig[status];

  return (
    <div className={cn("space-y-1", className)}>
      <Badge variant={config.variant} className={cn("gap-1.5 py-1", config.className)}>
        {config.icon}
        {config.text}
      </Badge>
      {status === "denied" && errorMessage && (
        <p className="text-xs text-destructive ml-0.5">{errorMessage}</p>
      )}
      {status === "granted" && tableName && (
        <p className="text-xs text-muted-foreground ml-0.5">
          Access confirmed for <code className="text-xs bg-muted px-1 rounded">{tableName}</code>
        </p>
      )}
    </div>
  );
}
