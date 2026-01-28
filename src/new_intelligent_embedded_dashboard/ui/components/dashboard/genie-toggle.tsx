import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import { Sparkles, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

interface GenieToggleProps {
  enabled: boolean;
  onToggle: (enabled: boolean) => void;
  isLoading?: boolean;
  disabled?: boolean;
  className?: string;
}

export function GenieToggle({
  enabled,
  onToggle,
  isLoading,
  disabled,
  className,
}: GenieToggleProps) {
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <Switch
        id="genie-toggle"
        checked={enabled}
        onCheckedChange={onToggle}
        disabled={disabled || isLoading}
      />
      <Label
        htmlFor="genie-toggle"
        className={cn(
          "flex items-center gap-1.5 cursor-pointer",
          disabled && "cursor-not-allowed opacity-50"
        )}
      >
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : (
          <Sparkles className={cn("h-4 w-4", enabled && "text-yellow-500")} />
        )}
        <span className="text-sm">Genie</span>
      </Label>
    </div>
  );
}
