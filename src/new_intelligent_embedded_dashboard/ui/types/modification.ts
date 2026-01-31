/**
 * Types for the Dashboard Modification Conversational UI
 */

/**
 * Source of a message in the context trace
 */
export type MessageSource = "system" | "llm" | "user";

/**
 * Classification of user intent
 */
export type ModificationIntent = "add" | "remove" | "modify" | "improve";

/**
 * Target audience for IMPROVE intent
 */
export type ModificationAudience = "leadership" | "analysts" | "operations" | "general";

/**
 * Status of a modification session
 */
export type ModificationStatus =
  | "idle"
  | "analyzing"
  | "awaiting_confirmation"
  | "applying"
  | "complete"
  | "error";

/**
 * Single entry in the context trace from backend
 */
export interface ContextTraceEntry {
  step: string;
  source: MessageSource;
  content: string;
  timestamp: string;
}

/**
 * A proposed widget change
 */
export interface WidgetProposal {
  action: "add" | "remove" | "modify";
  widget_type?: string;
  widget_name?: string;
  config?: Record<string, unknown>;
  position?: {
    x: number;
    y: number;
    width: number;
    height: number;
  };
  reason: string;
  validation_error?: string;
  suggestions?: string[];
}

/**
 * A message in the modification conversation thread
 */
export interface ModificationMessage {
  id: string;
  source: MessageSource;
  timestamp: string;
  content: string;
  
  /** For assistant messages with proposals */
  proposals?: WidgetProposal[];
  
  /** For system messages indicating a step */
  step?: string;
  status?: "pending" | "complete" | "error";
}

/**
 * Response from the modify dashboard API
 */
export interface ModifyDashboardResponse {
  session_id: string;
  reasoning: string;
  proposed_result?: {
    dashboard_id: string;
    modifications: {
      add: unknown[];
      remove: unknown[];
      modify: unknown[];
    };
    summary: string;
  };
  requires_confirmation: boolean;
  summary?: string;
  
  /** LangGraph-specific fields */
  intent?: ModificationIntent;
  audience?: ModificationAudience;
  context_trace: ContextTraceEntry[];
  proposed_changes: WidgetProposal[];
}

/**
 * Response from the confirm modification API
 */
export interface ConfirmModificationResponse {
  success: boolean;
  dashboard_id?: string;
  message?: string;
  error?: string;
}

/**
 * State for a modification session
 */
export interface ModificationSession {
  sessionId: string | null;
  dashboardId: string;
  intent: ModificationIntent | null;
  audience: ModificationAudience | null;
  messages: ModificationMessage[];
  currentProposals: WidgetProposal[];
  status: ModificationStatus;
  error: string | null;
}

/**
 * Props for converting context trace to messages
 */
export function contextTraceToMessages(
  contextTrace: ContextTraceEntry[],
  proposals: WidgetProposal[] = []
): ModificationMessage[] {
  const messages: ModificationMessage[] = [];
  
  for (const entry of contextTrace) {
    const message: ModificationMessage = {
      id: `${entry.step}-${entry.timestamp}`,
      source: entry.source,
      timestamp: entry.timestamp,
      content: entry.content,
      step: entry.step,
    };
    
    // Add proposals to the last LLM message
    if (entry.source === "llm" && proposals.length > 0) {
      // Check if this is a proposal step
      if (entry.step.startsWith("propose_")) {
        message.proposals = proposals;
      }
    }
    
    messages.push(message);
  }
  
  return messages;
}

/**
 * Format a timestamp for display
 */
export function formatTimestamp(timestamp: string): string {
  try {
    const date = new Date(timestamp);
    return date.toLocaleTimeString(undefined, {
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

/**
 * Get a human-readable label for a message source
 */
export function getSourceLabel(source: MessageSource): string {
  switch (source) {
    case "user":
      return "You";
    case "llm":
      return "Assistant";
    case "system":
      return "System";
    default:
      return "Unknown";
  }
}

/**
 * Get a human-readable label for an intent
 */
export function getIntentLabel(intent: ModificationIntent): string {
  switch (intent) {
    case "add":
      return "Add Widget";
    case "remove":
      return "Remove Widget";
    case "modify":
      return "Modify Widget";
    case "improve":
      return "Improve Dashboard";
    default:
      return "Modify";
  }
}

/**
 * Get a human-readable label for widget type
 */
export function getWidgetTypeLabel(widgetType: string): string {
  const labels: Record<string, string> = {
    counter: "Counter",
    bar_chart: "Bar Chart",
    line_chart: "Line Chart",
    pie_chart: "Pie Chart",
    table: "Table",
    filter: "Filter",
    pivot: "Pivot Table",
    text: "Text",
  };
  return labels[widgetType] || widgetType;
}
