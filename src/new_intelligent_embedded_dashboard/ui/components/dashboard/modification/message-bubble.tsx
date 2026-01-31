import { cn } from "@/lib/utils";
import { Loader2, CheckCircle, AlertCircle, User, Bot, Settings } from "lucide-react";
import type { ModificationMessage } from "@/types/modification";
import { formatTimestamp, getSourceLabel } from "@/types/modification";
import { ProposalCard } from "./proposal-card";

interface MessageBubbleProps {
  message: ModificationMessage;
}

export function MessageBubble({ message }: MessageBubbleProps) {
  const isUser = message.source === "user";
  const isSystem = message.source === "system";
  const isLlm = message.source === "llm";

  const getIcon = () => {
    if (isUser) return <User className="h-4 w-4" />;
    if (isSystem) return <Settings className="h-4 w-4" />;
    return <Bot className="h-4 w-4" />;
  };

  return (
    <div
      className={cn(
        "flex gap-3 mb-4",
        isUser && "justify-end"
      )}
    >
      {!isUser && (
        <div
          className={cn(
            "w-8 h-8 rounded-full flex items-center justify-center shrink-0",
            isSystem ? "bg-muted" : "bg-primary/10"
          )}
        >
          {getIcon()}
        </div>
      )}

      <div
        className={cn(
          "rounded-lg px-4 py-3 max-w-[85%]",
          isUser && "bg-primary text-primary-foreground",
          isLlm && "bg-muted",
          isSystem && "bg-muted/50 border border-border"
        )}
      >
        {/* Header */}
        <div
          className={cn(
            "flex items-center gap-2 mb-1 text-xs",
            isUser ? "text-primary-foreground/70" : "text-muted-foreground"
          )}
        >
          <span className="font-medium">{getSourceLabel(message.source)}</span>
          {message.step && (
            <>
              <span>-</span>
              <span className="capitalize">{message.step.replace(/_/g, " ")}</span>
            </>
          )}
          {message.timestamp && (
            <>
              <span>-</span>
              <span>{formatTimestamp(message.timestamp)}</span>
            </>
          )}
        </div>

        {/* Content */}
        <div className="text-sm whitespace-pre-wrap">{message.content}</div>

        {/* System status indicator */}
        {isSystem && message.status && (
          <div className="flex items-center gap-2 mt-2">
            {message.status === "pending" && (
              <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
            )}
            {message.status === "complete" && (
              <CheckCircle className="h-4 w-4 text-green-500" />
            )}
            {message.status === "error" && (
              <AlertCircle className="h-4 w-4 text-destructive" />
            )}
          </div>
        )}

        {/* Proposals */}
        {message.proposals && message.proposals.length > 0 && (
          <div className="mt-3 space-y-2">
            {message.proposals.map((proposal, index) => (
              <ProposalCard key={index} proposal={proposal} />
            ))}
          </div>
        )}
      </div>

      {isUser && (
        <div className="w-8 h-8 rounded-full bg-primary flex items-center justify-center shrink-0">
          <User className="h-4 w-4 text-primary-foreground" />
        </div>
      )}
    </div>
  );
}
