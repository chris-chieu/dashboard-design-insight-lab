import { Button } from "@/components/ui/button";
import { Loader2, CheckCircle2, X } from "lucide-react";

interface ActionButtonsProps {
  onApply: () => void;
  onCancel: () => void;
  isApplying?: boolean;
  disabled?: boolean;
}

export function ActionButtons({
  onApply,
  onCancel,
  isApplying = false,
  disabled = false,
}: ActionButtonsProps) {
  return (
    <div className="flex gap-2 mt-4">
      <Button
        onClick={onApply}
        disabled={disabled || isApplying}
        className="flex-1"
      >
        {isApplying ? (
          <>
            <Loader2 className="h-4 w-4 mr-2 animate-spin" />
            Applying...
          </>
        ) : (
          <>
            <CheckCircle2 className="h-4 w-4 mr-2" />
            Apply Changes
          </>
        )}
      </Button>
      <Button
        variant="outline"
        onClick={onCancel}
        disabled={disabled || isApplying}
        className="flex-1"
      >
        <X className="h-4 w-4 mr-2" />
        Cancel
      </Button>
    </div>
  );
}
