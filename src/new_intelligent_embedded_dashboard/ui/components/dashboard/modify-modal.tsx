import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Pencil,
  Loader2,
  CheckCircle2,
  RefreshCw,
  Send,
} from "lucide-react";

interface ModifyModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmit: (prompt: string) => void;
  onConfirm: () => void;
  onRefine: (feedback: string) => void;
  reasoning?: string;
  isLoading?: boolean;
  isConfirming?: boolean;
  isRefining?: boolean;
}

export function ModifyModal({
  open,
  onOpenChange,
  onSubmit,
  onConfirm,
  onRefine,
  reasoning,
  isLoading,
  isConfirming,
  isRefining,
}: ModifyModalProps) {
  const [prompt, setPrompt] = useState("");
  const [refineFeedback, setRefineFeedback] = useState("");
  const [showRefineInput, setShowRefineInput] = useState(false);

  const handleSubmit = () => {
    if (prompt.trim()) {
      onSubmit(prompt);
    }
  };

  const handleRefine = () => {
    if (refineFeedback.trim()) {
      onRefine(refineFeedback);
      setRefineFeedback("");
      setShowRefineInput(false);
    }
  };

  const resetForm = () => {
    setPrompt("");
    setRefineFeedback("");
    setShowRefineInput(false);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(isOpen) => {
        if (!isOpen) resetForm();
        onOpenChange(isOpen);
      }}
    >
      <DialogContent className="max-w-lg max-h-[80vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Pencil className="h-5 w-5" />
            Modify Dashboard
          </DialogTitle>
          <DialogDescription>
            Describe the changes you want to make to the dashboard
          </DialogDescription>
        </DialogHeader>

        {!reasoning ? (
          // Input Phase
          <div className="space-y-4">
            <div className="space-y-2">
              <Label>Modification Request</Label>
              <Textarea
                placeholder="e.g., Add a pie chart showing customer segments, change the counter to show revenue instead of count"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                rows={4}
                className="resize-none"
              />
            </div>

            <Button
              onClick={handleSubmit}
              disabled={isLoading || !prompt.trim()}
              className="w-full"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  <Send className="h-4 w-4 mr-2" />
                  Submit Request
                </>
              )}
            </Button>
          </div>
        ) : (
          // Reasoning Phase
          <ScrollArea className="flex-1 pr-4">
            <div className="space-y-4">
              {/* Reasoning */}
              <div className="space-y-2">
                <p className="text-sm font-medium">AI Analysis</p>
                <div className="rounded-md border bg-muted/30 p-3">
                  <pre className="whitespace-pre-wrap text-sm font-sans">
                    {reasoning}
                  </pre>
                </div>
              </div>

              {/* Refine Input */}
              {showRefineInput && (
                <div className="space-y-2">
                  <Textarea
                    placeholder="Provide feedback to adjust the modification plan..."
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
                      Send
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setShowRefineInput(false)}
                    >
                      Cancel
                    </Button>
                  </div>
                </div>
              )}

              {/* Actions */}
              <div className="flex gap-2">
                <Button
                  onClick={onConfirm}
                  disabled={isConfirming || isRefining}
                  className="flex-1"
                >
                  {isConfirming ? (
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4 mr-2" />
                  )}
                  Apply Changes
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
              </div>
            </div>
          </ScrollArea>
        )}
      </DialogContent>
    </Dialog>
  );
}
