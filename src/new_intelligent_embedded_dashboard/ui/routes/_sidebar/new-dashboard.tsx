import { useState, useCallback } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { toast } from "sonner";
import axios from "axios";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Loader2, Sparkles, LayoutDashboard, Info } from "lucide-react";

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

function NewDashboardPage() {
  // Data state
  const [catalogs] = useState<string[]>(["christophe_chieu", "samples", "hive_metastore"]);
  const [schemas, setSchemas] = useState<string[]>([]);
  const [tables, setTables] = useState<TableInfo[]>([]);
  const [selectedCatalog, setSelectedCatalog] = useState("");
  const [selectedSchema, setSelectedSchema] = useState("");
  const [selectedTable, setSelectedTable] = useState<TableInfo | null>(null);
  const [tableMetadata, setTableMetadata] = useState<TableMetadata | null>(null);
  const [permissionStatus, setPermissionStatus] = useState<PermissionStatus>("unknown");
  const [permissionError, setPermissionError] = useState<string | null>(null);

  // Generation state
  const [prompt, setPrompt] = useState("");
  const [pageState, setPageState] = useState<PageState>("select");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [reasoning, setReasoning] = useState<string | null>(null);
  const [widgets, setWidgets] = useState<WidgetSuggestion[]>([]);
  const [summary, setSummary] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);

  // Dashboard state
  const [dashboard, setDashboard] = useState<DashboardState | null>(null);
  const [dashboardRefreshSignal, setDashboardRefreshSignal] = useState(0);

  // Infusion/Modify state
  const [infusionReasoning, setInfusionReasoning] = useState<string | undefined>();
  const [infusionDesign, setInfusionDesign] = useState<DesignExtraction | undefined>();
  const [modifyReasoning, setModifyReasoning] = useState<string | undefined>();
  const [infusionSessionId, setInfusionSessionId] = useState<string | null>(null);
  const [modifySessionId, setModifySessionId] = useState<string | null>(null);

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

    try {
      const tableName = `${selectedTable.catalog}.${selectedTable.schema}.${selectedTable.table}`;
      const response = await axios.post("/api/generate", {
        prompt,
        table_name: tableName,
      });

      setSessionId(response.data.session_id);
      setReasoning(response.data.reasoning);
      setWidgets(response.data.widgets || []);
      setSummary(response.data.summary);
      setMessages([
        {
          id: "1",
          role: "user",
          content: prompt,
          timestamp: new Date().toISOString(),
        },
        {
          id: "2",
          role: "agent",
          content: "I've analyzed your request and prepared a dashboard design.",
          reasoning: response.data.reasoning,
          timestamp: new Date().toISOString(),
        },
      ]);
      setPageState("review");
    } catch (error: any) {
      toast.error(error.response?.data?.detail || "Failed to generate dashboard");
      setPageState("select");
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
      <div className="flex flex-col items-center justify-center min-h-[60vh] gap-4">
        <div className="relative">
          <Sparkles className="h-16 w-16 text-primary animate-pulse" />
        </div>
        <h2 className="text-xl font-semibold">Generating Dashboard...</h2>
        <p className="text-muted-foreground">AI is analyzing your request</p>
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
