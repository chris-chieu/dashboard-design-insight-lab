import { Loader2 } from "lucide-react";
import type { ModificationMessage } from "@/types/modification";
import { MessageBubble } from "./message-bubble";

interface MessageThreadProps {
  messages: ModificationMessage[];
  isLoading?: boolean;
}

export function MessageThread({ messages, isLoading }: MessageThreadProps) {
  if (messages.length === 0 && !isLoading) {
    return (
      <div className="flex flex-col items-center justify-center h-48 text-muted-foreground">
        <p className="text-sm">Start by describing what you want to change</p>
      </div>
    );
  }

  return (
    <div className="space-y-1 py-4">
      {messages.map((message) => (
        <MessageBubble key={message.id} message={message} />
      ))}

      {isLoading && (
        <div className="flex gap-3 mb-4">
          <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center shrink-0">
            <Loader2 className="h-4 w-4 animate-spin" />
          </div>
          <div className="rounded-lg px-4 py-3 bg-muted">
            <div className="flex items-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span className="text-sm text-muted-foreground">Analyzing...</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
