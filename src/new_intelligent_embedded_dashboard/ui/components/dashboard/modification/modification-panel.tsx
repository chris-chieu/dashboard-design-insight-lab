import { useState, useRef, useEffect, useCallback } from "react";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { MessageThread } from "./message-thread";
import { RefinementInput } from "./refinement-input";
import { ActionButtons } from "./action-buttons";
import type {
  ModificationMessage,
  ModificationStatus,
  WidgetProposal,
  ModifyDashboardResponse,
} from "@/types/modification";
import { contextTraceToMessages, getIntentLabel } from "@/types/modification";
import {
  useModifyDashboard,
  useRefineModification,
  useConfirmModification,
} from "@/lib/api";

interface ModificationPanelProps {
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
  dashboardId: string;
  onSuccess?: () => void;
}

export function ModificationPanel({
  isOpen,
  onOpenChange,
  dashboardId,
  onSuccess,
}: ModificationPanelProps) {
  const [messages, setMessages] = useState<ModificationMessage[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [intent, setIntent] = useState<string | null>(null);
  const [currentProposals, setCurrentProposals] = useState<WidgetProposal[]>([]);
  const [status, setStatus] = useState<ModificationStatus>("idle");
  const scrollRef = useRef<HTMLDivElement>(null);

  const modifyMutation = useModifyDashboard();
  const refineMutation = useRefineModification();
  const confirmMutation = useConfirmModification();

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  // Reset state when panel closes
  useEffect(() => {
    if (!isOpen) {
      setMessages([]);
      setSessionId(null);
      setIntent(null);
      setCurrentProposals([]);
      setStatus("idle");
    }
  }, [isOpen]);

  const processResponse = useCallback((result: ModifyDashboardResponse) => {
    // Convert context trace to messages, attaching proposals to last LLM message
    const newMessages = contextTraceToMessages(
      result.context_trace,
      result.proposed_changes
    );

    setMessages(newMessages);
    setSessionId(result.session_id);
    setIntent(result.intent || null);
    setCurrentProposals(result.proposed_changes || []);
    setStatus("awaiting_confirmation");
  }, []);

  const handleInitialRequest = useCallback(
    async (prompt: string) => {
      // Add user message immediately
      const userMessage: ModificationMessage = {
        id: `user-${Date.now()}`,
        source: "user",
        timestamp: new Date().toISOString(),
        content: prompt,
      };
      setMessages([userMessage]);
      setStatus("analyzing");

      try {
        const response = await modifyMutation.mutateAsync({
          data: { prompt },
          params: { dashboard_id: dashboardId },
        });

        // Extract data from AxiosResponse
        const result = response.data as ModifyDashboardResponse;
        processResponse(result);
      } catch (error) {
        setStatus("error");
        const errorMessage: ModificationMessage = {
          id: `error-${Date.now()}`,
          source: "system",
          timestamp: new Date().toISOString(),
          content:
            error instanceof Error
              ? error.message
              : "An error occurred while analyzing your request",
          status: "error",
        };
        setMessages((prev) => [...prev, errorMessage]);
      }
    },
    [dashboardId, modifyMutation, processResponse]
  );

  const handleRefine = useCallback(
    async (feedback: string) => {
      if (!sessionId) return;

      // Add user feedback message
      const userMessage: ModificationMessage = {
        id: `user-${Date.now()}`,
        source: "user",
        timestamp: new Date().toISOString(),
        content: feedback,
      };
      setMessages((prev) => [...prev, userMessage]);
      setStatus("analyzing");

      try {
        const response = await refineMutation.mutateAsync({
          sessionId,
          data: { feedback },
        });

        // Extract data from AxiosResponse
        const result = response.data as ModifyDashboardResponse;
        processResponse(result);
      } catch (error) {
        setStatus("awaiting_confirmation");
        const errorMessage: ModificationMessage = {
          id: `error-${Date.now()}`,
          source: "system",
          timestamp: new Date().toISOString(),
          content:
            error instanceof Error ? error.message : "Failed to refine request",
          status: "error",
        };
        setMessages((prev) => [...prev, errorMessage]);
      }
    },
    [sessionId, refineMutation, processResponse]
  );

  const handleApply = useCallback(async () => {
    if (!sessionId) return;
    setStatus("applying");

    // Add applying message
    const applyingMessage: ModificationMessage = {
      id: `apply-${Date.now()}`,
      source: "system",
      timestamp: new Date().toISOString(),
      content: "Applying changes to dashboard...",
      step: "apply",
      status: "pending",
    };
    setMessages((prev) => [...prev, applyingMessage]);

    try {
      await confirmMutation.mutateAsync({
        sessionId,
        data: { apply: true },
      });

      // Update to success
      setMessages((prev) =>
        prev.map((m) =>
          m.step === "apply"
            ? { ...m, content: "Changes applied successfully!", status: "complete" as const }
            : m
        )
      );

      setStatus("complete");

      // Call success callback and close after delay
      if (onSuccess) {
        setTimeout(() => {
          onSuccess();
          onOpenChange(false);
        }, 1500);
      } else {
        setTimeout(() => onOpenChange(false), 1500);
      }
    } catch (error) {
      setStatus("error");
      setMessages((prev) =>
        prev.map((m) =>
          m.step === "apply"
            ? {
                ...m,
                content:
                  error instanceof Error
                    ? error.message
                    : "Failed to apply changes",
                status: "error" as const,
              }
            : m
        )
      );
    }
  }, [sessionId, confirmMutation, onSuccess, onOpenChange]);

  const handleCancel = useCallback(() => {
    onOpenChange(false);
  }, [onOpenChange]);

  const isLoading = status === "analyzing" || status === "applying";
  const showActionButtons =
    status === "awaiting_confirmation" && currentProposals.length > 0;

  return (
    <Sheet open={isOpen} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        className="w-[500px] sm:w-[600px] flex flex-col p-0"
      >
        <SheetHeader className="px-6 py-4 border-b">
          <SheetTitle className="flex items-center gap-2">
            Modify Dashboard
            {intent && (
              <Badge variant="secondary" className="font-normal">
                {getIntentLabel(intent as "add" | "remove" | "modify" | "improve")}
              </Badge>
            )}
          </SheetTitle>
        </SheetHeader>

        {/* Message Thread */}
        <ScrollArea ref={scrollRef} className="flex-1 px-6">
          <MessageThread messages={messages} isLoading={isLoading} />
        </ScrollArea>

        {/* Input Area */}
        <div className="border-t px-6 py-4 space-y-4">
          {status === "idle" && (
            <RefinementInput
              placeholder="What would you like to change?"
              onSubmit={handleInitialRequest}
              disabled={false}
            />
          )}

          {status === "awaiting_confirmation" && (
            <>
              <RefinementInput
                placeholder="Request changes or provide feedback..."
                onSubmit={handleRefine}
                disabled={false}
              />
              {showActionButtons && (
                <ActionButtons
                  onApply={handleApply}
                  onCancel={handleCancel}
                  isApplying={false}
                />
              )}
            </>
          )}

          {status === "analyzing" && (
            <RefinementInput
              placeholder="Analyzing..."
              onSubmit={() => {}}
              disabled={true}
            />
          )}

          {status === "applying" && (
            <ActionButtons
              onApply={() => {}}
              onCancel={() => {}}
              isApplying={true}
              disabled={true}
            />
          )}

          {status === "complete" && (
            <div className="text-center text-sm text-muted-foreground">
              Changes applied. Closing...
            </div>
          )}

          {status === "error" && (
            <RefinementInput
              placeholder="Try a different request..."
              onSubmit={handleInitialRequest}
              disabled={false}
            />
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
