import { useState, useCallback, useRef, useEffect } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { toast } from "sonner";
import axios from "axios";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Loader2, Sparkles, LayoutDashboard, Info, Brain, Search } from "lucide-react";

import {
  TableSelector,
  PermissionBadge,
  TableMetadataPanel,
  ReasoningPanel,
  ConversationThread,
  DashboardEmbed,
  ActionBar,
} from "@/components/dashboard";

// Types
interface TableInfo {
  catalog: string;
  schema: string;
  table: string;
  table_type?: string;
  user_has_permission?: boolean;
}

interface ColumnInfo {
  name: string;
  data_type: string;
  comment?: string | null;
  is_measure?: boolean;
}

interface TableMetadata {
  catalog: string;
  schema: string;
  table: string;
  table_description?: string | null;
  columns: ColumnInfo[];
  is_metric_view?: boolean;
}

interface WidgetSuggestion {
  widget_type: string;
  title?: string;
  reason?: string;
}

interface Message {
  id: string;
  role: "user" | "agent";
  content: string;
  reasoning?: string;
  timestamp: string;
}

interface ProgressStep {
  step: string;
  source: string;
  content: string;
}

interface DashboardState {
  dashboard_id: string;
  name: string;
  embed_url?: string;
  dashboard_url?: string;
  genie_enabled: boolean;
}

interface DesignExtraction {
  canvas_background_color: string;
  widget_background_color: string;
  widget_border_color: string;
  font_color: string;
  visualization_colors: string[];
  font_family: string;
}

type PermissionStatus = "checking" | "granted" | "denied" | "unknown";

// Page flow states
type PageState = "select" | "generating" | "review" | "created";

export const Route = createFileRoute("/_sidebar/new-dashboard")({
  component: NewDashboardPage,
});

// Module-level store: survives route unmount/remount during client-side navigation
// (the JS module stays loaded even though the component unmounts). This is the source
// of truth and does NOT depend on Web Storage being available. sessionStorage is a
// best-effort mirror so state can also survive a full tab reload when storage works.
const persistedState: Record<string, unknown> = {};

function usePersistentState<T>(
  key: string,
  initial: T,
): [T, React.Dispatch<React.SetStateAction<T>>] {
  const storageKey = `new-dashboard:${key}`;
  const [value, setValue] = useState<T>(() => {
    if (storageKey in persistedState) return persistedState[storageKey] as T;
    try {
      const raw = sessionStorage.getItem(storageKey);
      if (raw !== null) {
        const parsed = JSON.parse(raw) as T;
        persistedState[storageKey] = parsed;
        return parsed;
      }
    } catch {
      /* storage unavailable — fall back to in-memory only */
    }
    return initial;
  });
  useEffect(() => {
    persistedState[storageKey] = value;
    try {
      if (value === undefined) sessionStorage.removeItem(storageKey);
      else sessionStorage.setItem(storageKey, JSON.stringify(value));
    } catch {
      /* storage full / unavailable — module-level store still persists */
    }
  }, [storageKey, value]);
  return [value, setValue];
}

function NewDashboardPage() {
  // Data state
  const [catalogs, setCatalogs] = useState<string[]>([]);
  const [schemas, setSchemas] = useState<string[]>([]);
  const [tables, setTables] = useState<TableInfo[]>([]);
  const [selectedCatalog, setSelectedCatalog] = usePersistentState("selectedCatalog", "");
  const [selectedSchema, setSelectedSchema] = usePersistentState("selectedSchema", "");
  const [selectedTable, setSelectedTable] = usePersistentState<TableInfo | null>("selectedTable", null);
  const [tableMetadata, setTableMetadata] = usePersistentState<TableMetadata | null>("tableMetadata", null);
  const [permissionStatus, setPermissionStatus] = usePersistentState<PermissionStatus>("permissionStatus", "unknown");
  const [permissionError, setPermissionError] = useState<string | null>(null);

  // Generation state
  const [prompt, setPrompt] = usePersistentState("prompt", "");
  const [pageState, setPageState] = usePersistentState<PageState>("pageState", "select");
  const [sessionId, setSessionId] = usePersistentState<string | null>("sessionId", null);
  const [reasoning, setReasoning] = usePersistentState<string | null>("reasoning", null);
  const [widgets, setWidgets] = usePersistentState<WidgetSuggestion[]>("widgets", []);
  const [summary, setSummary] = usePersistentState<string | null>("summary", null);
  const [messages, setMessages] = usePersistentState<Message[]>("messages", []);
  const [progressSteps, setProgressSteps] = useState<ProgressStep[]>([]);

  // Dashboard state
  const [dashboard, setDashboard] = usePersistentState<DashboardState | null>("dashboard", null);
  const [dashboardRefreshSignal, setDashboardRefreshSignal] = useState(0);

  // Infusion/Modify state
  const [infusionReasoning, setInfusionReasoning] = usePersistentState<string | undefined>("infusionReasoning", undefined);
  const [infusionDesign, setInfusionDesign] = usePersistentState<DesignExtraction | undefined>("infusionDesign", undefined);
  const [modifyReasoning, setModifyReasoning] = usePersistentState<string | undefined>("modifyReasoning", undefined);
  const [infusionSessionId, setInfusionSessionId] = usePersistentState<string | null>("infusionSessionId", null);
  const [modifySessionId, setModifySessionId] = usePersistentState<string | null>("modifySessionId", null);

  // If we navigated away mid-generation, don't return to a stuck spinner.
  useEffect(() => {
    if (pageState === "generating") setPageState("select");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Load the catalogs the signed-in user can access.
  useEffect(() => {
    let cancelled = false;
    axios
      .get("/api/catalogs")
      .then((r) => {
        if (!cancelled) setCatalogs(r.data?.catalogs ?? []);
      })
      .catch(() => {
        if (!cancelled) toast.error("Failed to load catalogs");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Loading states
  const [isLoadingSchemas, setIsLoadingSchemas] = useState(false);
  const [isLoadingTables, setIsLoadingTables] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isConfirming, setIsConfirming] = useState(false);
  const [isRefining, setIsRefining] = useState(false);
  const [isGenieLoading, setIsGenieLoading] = useState(false);
  const [isInfusionLoading, setIsInfusionLoading] = useState(false);
  const [isInfusionConfirming, setIsInfusionConfirming] = useState(false);
  const [isInfusionRefining, setIsInfusionRefining] = useState(false);
  const [isModifyLoading, setIsModifyLoading] = useState(false);
  const [isModifyConfirming, setIsModifyConfirming] = useState(false);
  const [isModifyRefining, setIsModifyRefining] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  // Warehouse ID (from config or env)
  const warehouseId = import.meta.env.VITE_WAREHOUSE_ID || "";

  // Handlers
  const handleCatalogChange = useCallback(async (catalog: string) => {
    setSelectedCatalog(catalog);
    setSelectedSchema("");
    setSelectedTable(null);
    setTableMetadata(null);
    setPermissionStatus("unknown");
    setSchemas([]);
    setTables([]);

    // Fetch schemas
    setIsLoadingSchemas(true);
    try {
      const response = await axios.get("/api/schemas", {
        params: { catalog },
      });
      setSchemas(response.data.schemas || []);
    } catch (error: any) {
      toast.error(error.response?.data?.detail || "Failed to load schemas");
      setSchemas([]);
    } finally {
      setIsLoadingSchemas(false);
    }
  }, []);

  const handleSchemaChange = useCallback(
    async (schema: string) => {
      setSelectedSchema(schema);
      setSelectedTable(null);
      setTableMetadata(null);
      setPermissionStatus("unknown");
      setTables([]);

      // Fetch tables
      setIsLoadingTables(true);
      try {
        const response = await axios.get("/api/tables", {
          params: { catalog: selectedCatalog, schema },
        });
        setTables(response.data.tables || []);
      } catch (error) {
        toast.error("Failed to load tables");
        // Fallback mock data for demo
        setTables([
          { catalog: selectedCatalog, schema, table: "users", table_type: "MANAGED" },
          { catalog: selectedCatalog, schema, table: "orders", table_type: "MANAGED" },
          { catalog: selectedCatalog, schema, table: "products", table_type: "VIEW" },
        ]);
      } finally {
        setIsLoadingTables(false);
      }
    },
    [selectedCatalog]
  );

  const handleTableSelect = useCallback(
    async (table: TableInfo) => {
      setSelectedTable(table);
      setPermissionStatus("checking");
      setPermissionError(null);
      setTableMetadata(null);

      try {
        // Check permissions
        const permResponse = await axios.get(
          `/api/tables/${table.catalog}/${table.schema}/${table.table}/permissions`,
          { params: { warehouse_id: warehouseId } }
        );

        if (permResponse.data.has_permission) {
          setPermissionStatus("granted");

          // Get table metadata
          const metaResponse = await axios.get(
            `/api/tables/${table.catalog}/${table.schema}/${table.table}/metadata`
          );
          setTableMetadata(metaResponse.data);
        } else {
          setPermissionStatus("denied");
          setPermissionError(permResponse.data.error_message);
        }
      } catch (error: any) {
        // For demo, assume permission granted and show mock metadata
        setPermissionStatus("granted");
        setTableMetadata({
          catalog: table.catalog,
          schema: table.schema,
          table: table.table,
          table_description: "Sample table for demonstration",
          columns: [
            { name: "id", data_type: "BIGINT", comment: "Primary key" },
            { name: "name", data_type: "STRING", comment: "Name field" },
            { name: "created_at", data_type: "TIMESTAMP", comment: "Creation timestamp" },
            { name: "amount", data_type: "DOUBLE", comment: "Amount value" },
            { name: "status", data_type: "STRING", comment: "Status code" },
          ],
          is_metric_view: false,
        });
      }
    },
    [warehouseId]
  );

  const handleGenerate = useCallback(async () => {
    if (!selectedTable || !prompt.trim()) return;

    setIsGenerating(true);
    setPageState("generating");
    setProgressSteps([]);

    const tableName = `${selectedTable.catalog}.${selectedTable.schema}.${selectedTable.table}`;

    // Move to the review screen once we have the final agent response.
    const goToReview = (data: any) => {
      setSessionId(data.session_id);
      setReasoning(data.reasoning);
      setWidgets(data.widgets || []);
      setSummary(data.summary);
      setMessages([
        { id: "1", role: "user", content: prompt, timestamp: new Date().toISOString() },
        {
          id: "2",
          role: "agent",
          content: "I've analyzed your request and prepared a dashboard design.",
          reasoning: data.reasoning,
          timestamp: new Date().toISOString(),
        },
      ]);
      setPageState("review");
    };

    try {
      // Stream the agent's reason/act/observe steps live via SSE.
      const response = await fetch("/api/generate/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, table_name: tableName }),
      });
      if (!response.ok || !response.body) {
        throw new Error(`Stream request failed (${response.status})`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let streamDone = false;
      let finished = false;

      while (!streamDone) {
        const { value, done } = await reader.read();
        streamDone = done;
        buffer += decoder.decode(value || new Uint8Array(), { stream: !streamDone });

        let sep: number;
        while ((sep = buffer.indexOf("\n\n")) !== -1) {
          const frame = buffer.slice(0, sep);
          buffer = buffer.slice(sep + 2);

          let event = "message";
          const dataLines: string[] = [];
          for (const line of frame.split("\n")) {
            if (line.startsWith("event:")) event = line.slice(6).trim();
            else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
          }
          if (!dataLines.length) continue;

          let data: any;
          try {
            data = JSON.parse(dataLines.join("\n"));
          } catch {
            continue;
          }

          if (event === "session") {
            setSessionId(data.session_id);
          } else if (event === "step") {
            setProgressSteps((prev) => [...prev, data]);
          } else if (event === "done") {
            finished = true;
            goToReview(data);
          } else if (event === "error") {
            throw new Error(data.detail || "Generation failed");
          }
        }
      }

      if (!finished) throw new Error("Stream ended before completion");
    } catch (streamErr: any) {
      // Fallback to the blocking endpoint so a streaming/proxy hiccup never hard-fails generation.
      try {
        const response = await axios.post("/api/generate", { prompt, table_name: tableName });
        goToReview(response.data);
      } catch (error: any) {
        toast.error(
          error.response?.data?.detail || streamErr.message || "Failed to generate dashboard"
        );
        setPageState("select");
      }
    } finally {
      setIsGenerating(false);
    }
  }, [selectedTable, prompt]);

  const handleRefine = useCallback(
    async (feedback: string) => {
      if (!sessionId) return;

      setIsRefining(true);

      try {
        const response = await axios.post(`/api/generate/${sessionId}/refine`, {
          feedback,
        });

        setReasoning(response.data.reasoning);
        setSummary(response.data.summary);
        setMessages((prev) => [
          ...prev,
          {
            id: String(Date.now()),
            role: "user",
            content: feedback,
            timestamp: new Date().toISOString(),
          },
          {
            id: String(Date.now() + 1),
            role: "agent",
            content: "I've refined the design based on your feedback.",
            reasoning: response.data.reasoning,
            timestamp: new Date().toISOString(),
          },
        ]);
      } catch (error: any) {
        toast.error(error.response?.data?.detail || "Failed to refine");
      } finally {
        setIsRefining(false);
      }
    },
    [sessionId]
  );

  const handleConfirm = useCallback(async () => {
    if (!sessionId) return;

    setIsConfirming(true);

    try {
      const response = await axios.post(`/api/generate/${sessionId}/confirm`, {
        apply: true,
      });

      setDashboard({
        dashboard_id: response.data.dashboard_id,
        name: response.data.name,
        embed_url: response.data.embed_url,
        dashboard_url: response.data.dashboard_url,
        genie_enabled: response.data.genie_enabled || false,
      });
      setPageState("created");
      toast.success("Dashboard created successfully!");
    } catch (error: any) {
      toast.error(error.response?.data?.detail || "Failed to create dashboard");
    } finally {
      setIsConfirming(false);
    }
  }, [sessionId]);

  const handleGenieToggle = useCallback(
    async (enabled: boolean) => {
      if (!dashboard) return;

      setIsGenieLoading(true);

      try {
        await axios.patch(`/api/dashboards/${dashboard.dashboard_id}/genie`, {
          enabled,
        });
        setDashboard((prev) => (prev ? { ...prev, genie_enabled: enabled } : prev));
        setDashboardRefreshSignal((prev) => prev + 1);
        toast.success(`Genie ${enabled ? "enabled" : "disabled"}`);
      } catch (error: any) {
        toast.error("Failed to toggle Genie");
      } finally {
        setIsGenieLoading(false);
      }
    },
    [dashboard]
  );

  const handleInfusionSubmit = useCallback(
    async (mode: "image" | "prompt", content: string) => {
      if (!dashboard) return;

      setIsInfusionLoading(true);
      setInfusionReasoning(undefined);
      setInfusionDesign(undefined);

      try {
        const response = await axios.post("/api/infusion/preview", {
          dashboard_id: dashboard.dashboard_id,
          mode,
          content,
        });

        setInfusionSessionId(response.data.session_id);
        setInfusionReasoning(response.data.reasoning);
        setInfusionDesign(response.data.design);
      } catch (error: any) {
        toast.error(error.response?.data?.detail || "Failed to generate design");
      } finally {
        setIsInfusionLoading(false);
      }
    },
    [dashboard]
  );

  const handleInfusionConfirm = useCallback(async () => {
    if (!infusionSessionId) return;

    setIsInfusionConfirming(true);

    try {
      await axios.post(`/api/infusion/${infusionSessionId}/confirm`, {
        apply: true,
      });
      toast.success("Design applied successfully!");
      setInfusionReasoning(undefined);
      setInfusionDesign(undefined);
      setInfusionSessionId(null);
      setDashboardRefreshSignal((prev) => prev + 1);
    } catch (error: any) {
      toast.error("Failed to apply design");
    } finally {
      setIsInfusionConfirming(false);
    }
  }, [infusionSessionId]);

  const handleInfusionRefine = useCallback(
    async (feedback: string) => {
      if (!infusionSessionId) return;

      setIsInfusionRefining(true);

      try {
        const response = await axios.post(`/api/infusion/${infusionSessionId}/refine`, {
          feedback,
        });
        setInfusionReasoning(response.data.reasoning);
        setInfusionDesign(response.data.design);
      } catch (error: any) {
        toast.error("Failed to refine design");
      } finally {
        setIsInfusionRefining(false);
      }
    },
    [infusionSessionId]
  );

  const handleModifySubmit = useCallback(
    async (modifyPrompt: string) => {
      if (!dashboard) return;

      setIsModifyLoading(true);
      setModifyReasoning(undefined);

      try {
        const response = await axios.post("/api/modify", null, {
          params: { dashboard_id: dashboard.dashboard_id },
          data: { prompt: modifyPrompt },
        });

        setModifySessionId(response.data.session_id);
        setModifyReasoning(response.data.reasoning);
      } catch (error: any) {
        toast.error(error.response?.data?.detail || "Failed to analyze modifications");
      } finally {
        setIsModifyLoading(false);
      }
    },
    [dashboard]
  );

  const handleModifyConfirm = useCallback(async () => {
    if (!modifySessionId) return;

    setIsModifyConfirming(true);

    try {
      await axios.post(`/api/modify/${modifySessionId}/confirm`, {
        apply: true,
      });
      toast.success("Modifications applied successfully!");
      setModifyReasoning(undefined);
      setModifySessionId(null);
      setDashboardRefreshSignal((prev) => prev + 1);
    } catch (error: any) {
      toast.error("Failed to apply modifications");
    } finally {
      setIsModifyConfirming(false);
    }
  }, [modifySessionId]);

  const handleModifyRefine = useCallback(
    async (feedback: string) => {
      if (!modifySessionId) return;

      setIsModifyRefining(true);

      try {
        const response = await axios.post(`/api/modify/${modifySessionId}/refine`, {
          feedback,
        });
        setModifyReasoning(response.data.reasoning);
      } catch (error: any) {
        toast.error("Failed to refine modifications");
      } finally {
        setIsModifyRefining(false);
      }
    },
    [modifySessionId]
  );

  const handleDelete = useCallback(async () => {
    if (!dashboard) return;

    setIsDeleting(true);

    try {
      await axios.delete(`/api/dashboards/${dashboard.dashboard_id}`);
      toast.success("Dashboard deleted");
      setDashboard(null);
      setPageState("select");
      setPrompt("");
      setSessionId(null);
      setReasoning(null);
      setWidgets([]);
      setMessages([]);
    } catch (error: any) {
      toast.error("Failed to delete dashboard");
    } finally {
      setIsDeleting(false);
    }
  }, [dashboard]);

  const handleStartOver = () => {
    setPageState("select");
    setSessionId(null);
    setReasoning(null);
    setWidgets([]);
    setSummary(null);
    setMessages([]);
    setPrompt("");
    setProgressSteps([]);
    setDashboard(null);
    setInfusionReasoning(undefined);
    setInfusionDesign(undefined);
    setModifyReasoning(undefined);
    setInfusionSessionId(null);
    setModifySessionId(null);
  };

  // Render based on page state
  if (pageState === "created" && dashboard) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">{dashboard.name}</h1>
            <p className="text-muted-foreground text-sm">
              Dashboard created successfully
            </p>
          </div>
          <Button variant="outline" onClick={handleStartOver}>
            Create Another
          </Button>
        </div>

        <ActionBar
          dashboardName={dashboard.name}
          genieEnabled={dashboard.genie_enabled}
          onGenieToggle={handleGenieToggle}
          onInfusionSubmit={handleInfusionSubmit}
          onInfusionConfirm={handleInfusionConfirm}
          onInfusionRefine={handleInfusionRefine}
          onModifySubmit={handleModifySubmit}
          onModifyConfirm={handleModifyConfirm}
          onModifyRefine={handleModifyRefine}
          onDelete={handleDelete}
          infusionReasoning={infusionReasoning}
          infusionDesign={infusionDesign}
          modifyReasoning={modifyReasoning}
          isGenieLoading={isGenieLoading}
          isInfusionLoading={isInfusionLoading}
          isInfusionConfirming={isInfusionConfirming}
          isInfusionRefining={isInfusionRefining}
          isModifyLoading={isModifyLoading}
          isModifyConfirming={isModifyConfirming}
          isModifyRefining={isModifyRefining}
          isDeleting={isDeleting}
        />

        {dashboard.embed_url && (
          <DashboardEmbed
            embedUrl={dashboard.embed_url}
            dashboardUrl={dashboard.dashboard_url}
            title={dashboard.name}
            height="700px"
            refreshSignal={dashboardRefreshSignal}
          />
        )}
      </div>
    );
  }

  if (pageState === "generating") {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh] gap-4 w-full">
        <div className="relative">
          <Sparkles className="h-16 w-16 text-primary animate-pulse" />
        </div>
        <h2 className="text-xl font-semibold">Generating Dashboard...</h2>
        <p className="text-muted-foreground">
          {progressSteps.length > 0
            ? "Inspecting your data and reasoning about the best widgets"
            : "AI is analyzing your request"}
        </p>
        {progressSteps.length > 0 && (
          <ReasoningStream steps={progressSteps} />
        )}
        <Loader2 className="h-6 w-6 animate-spin text-primary" />
      </div>
    );
  }

  if (pageState === "review" && reasoning) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">Review Dashboard Design</h1>
            <p className="text-muted-foreground text-sm">
              Review the AI's analysis and confirm or refine
            </p>
          </div>
          <Button variant="ghost" onClick={handleStartOver}>
            Start Over
          </Button>
        </div>

        <div className="grid lg:grid-cols-3 gap-6">
          {/* Left: Context */}
          <div className="space-y-4">
            {selectedTable && tableMetadata && (
              <TableMetadataPanel
                catalog={tableMetadata.catalog}
                schema={tableMetadata.schema}
                table={tableMetadata.table}
                description={tableMetadata.table_description}
                columns={tableMetadata.columns}
                isMetricView={tableMetadata.is_metric_view}
              />
            )}

            <ConversationThread messages={messages} />
          </div>

          {/* Right: Reasoning */}
          <div className="lg:col-span-2">
            <ReasoningPanel
              reasoning={reasoning}
              widgets={widgets}
              summary={summary || undefined}
              isLoading={false}
              onConfirm={handleConfirm}
              onRefine={handleRefine}
              isConfirming={isConfirming}
              isRefining={isRefining}
            />
          </div>
        </div>
      </div>
    );
  }

  // Default: Selection state
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <LayoutDashboard className="h-7 w-7" />
          New Dashboard
        </h1>
        <p className="text-muted-foreground text-sm mt-1">
          Create an AI-powered dashboard from your data
        </p>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        {/* Left Column: Data Selection */}
        <div className="space-y-4">
          <TableSelector
            catalogs={catalogs}
            onCatalogChange={handleCatalogChange}
            schemas={schemas}
            onSchemaChange={handleSchemaChange}
            tables={tables}
            onTableSelect={handleTableSelect}
            selectedCatalog={selectedCatalog}
            selectedSchema={selectedSchema}
            selectedTable={selectedTable}
            isLoadingSchemas={isLoadingSchemas}
            isLoadingTables={isLoadingTables}
          />

          {selectedTable && (
            <PermissionBadge
              status={permissionStatus}
              tableName={
                selectedTable
                  ? `${selectedTable.catalog}.${selectedTable.schema}.${selectedTable.table}`
                  : undefined
              }
              errorMessage={permissionError || undefined}
            />
          )}

          {tableMetadata && permissionStatus === "granted" && (
            <TableMetadataPanel
              catalog={tableMetadata.catalog}
              schema={tableMetadata.schema}
              table={tableMetadata.table}
              description={tableMetadata.table_description}
              columns={tableMetadata.columns}
              isMetricView={tableMetadata.is_metric_view}
            />
          )}
        </div>

        {/* Right Column: AI Prompt */}
        <div className="space-y-4">
          <Card>
            <CardHeader className="pb-4">
              <CardTitle className="text-lg flex items-center gap-2">
                <Sparkles className="h-5 w-5" />
                AI Dashboard Generator
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {permissionStatus !== "granted" ? (
                <Alert>
                  <Info className="h-4 w-4" />
                  <AlertDescription>
                    Select a table with proper permissions to start generating your
                    dashboard.
                  </AlertDescription>
                </Alert>
              ) : (
                <>
                  <div className="space-y-2">
                    <Label htmlFor="prompt">
                      Describe your dashboard
                    </Label>
                    <Textarea
                      id="prompt"
                      placeholder="e.g., Create a dashboard showing monthly revenue trends, top performing products, and customer acquisition metrics with filters for date range and region"
                      value={prompt}
                      onChange={(e) => setPrompt(e.target.value)}
                      rows={5}
                      className="resize-none"
                    />
                  </div>

                  <Button
                    onClick={handleGenerate}
                    disabled={!prompt.trim() || isGenerating}
                    className="w-full"
                    size="lg"
                  >
                    {isGenerating ? (
                      <>
                        <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                        Generating...
                      </>
                    ) : (
                      <>
                        <Sparkles className="h-4 w-4 mr-2" />
                        Generate Dashboard
                      </>
                    )}
                  </Button>
                </>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

// Live view of the ReAct agent's reason/act/observe trace as it streams in.
function ReasoningStream({ steps }: { steps: ProgressStep[] }) {
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [steps.length]);

  return (
    <ScrollArea className="w-full max-w-2xl h-72 rounded-md border bg-muted/30 p-4 text-left">
      <div className="space-y-2">
        {steps.map((s, i) => (
          <ReasoningStepLine key={i} step={s} />
        ))}
        <div ref={endRef} />
      </div>
    </ScrollArea>
  );
}

function ReasoningStepLine({ step }: { step: ProgressStep }) {
  const { step: name, content } = step;

  if (name === "user_prompt") return null;

  if (name.startsWith("act:")) {
    const tool = name.slice(4);
    return (
      <div className="flex items-start gap-2 text-sm">
        <Badge variant="secondary" className="shrink-0 gap-1">
          <Search className="h-3 w-3" />
          {tool}
        </Badge>
        <span className="text-muted-foreground font-mono text-xs break-all">{content}</span>
      </div>
    );
  }

  if (name.startsWith("observe:")) {
    const preview = content.length > 220 ? `${content.slice(0, 220)}…` : content;
    return (
      <div className="flex items-start gap-2 pl-1 text-xs text-muted-foreground">
        <span className="shrink-0">↳ observed</span>
        <span className="font-mono break-all">{preview}</span>
      </div>
    );
  }

  // reason_* — the agent's thinking
  return (
    <div className="flex items-start gap-2 text-sm">
      <Brain className="h-4 w-4 shrink-0 mt-0.5 text-primary" />
      <span className="text-foreground">{content}</span>
    </div>
  );
}
