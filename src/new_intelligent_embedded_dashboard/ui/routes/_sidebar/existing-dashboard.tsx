import { useState, useCallback } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { toast } from "sonner";
import axios from "axios";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import {
  Loader2,
  FolderOpen,
  Search,
  CheckCircle2,
  XCircle,
  AlertCircle,
} from "lucide-react";

import { DashboardEmbed, ActionBar } from "@/components/dashboard";

// Types
interface DashboardState {
  dashboard_id: string;
  name: string;
  embed_url?: string;
  dashboard_url?: string;
  genie_enabled: boolean;
  serialized_config?: Record<string, unknown>;
}

interface DesignExtraction {
  canvas_background_color: string;
  widget_background_color: string;
  widget_border_color: string;
  font_color: string;
  visualization_colors: string[];
  font_family: string;
}

interface MetricsDiscoveryResult {
  dashboard_id: string;
  widget_definitions: Array<{
    title: string;
    widget_type: string;
    page?: string;
    x_field?: string;
    y_field?: string;
    value_field?: string;
    color_field?: string;
  }>;
  insights: Array<{
    widget_title: string;
    metric_description: string;
    calculation_explanation: string;
    business_insight: string;
  }>;
  total_widgets: number;
  analysis_text?: string;
}

type LoadStatus = "idle" | "loading" | "success" | "error";

export const Route = createFileRoute("/_sidebar/existing-dashboard")({
  component: ExistingDashboardPage,
});

function ExistingDashboardPage() {
  // Dashboard ID input state
  const [dashboardId, setDashboardId] = useState("");
  const [loadStatus, setLoadStatus] = useState<LoadStatus>("idle");
  const [loadError, setLoadError] = useState<string | null>(null);

  // Dashboard state
  const [dashboard, setDashboard] = useState<DashboardState | null>(null);

  // Infusion state
  const [infusionReasoning, setInfusionReasoning] = useState<string | undefined>();
  const [infusionDesign, setInfusionDesign] = useState<DesignExtraction | undefined>();
  const [infusionSessionId, setInfusionSessionId] = useState<string | null>(null);

  // Modify state
  const [modifyReasoning, setModifyReasoning] = useState<string | undefined>();
  const [modifySessionId, setModifySessionId] = useState<string | null>(null);

  // Metrics discovery state
  const [metricsResult, setMetricsResult] = useState<MetricsDiscoveryResult | undefined>();
  const [metricsError, setMetricsError] = useState<string | undefined>();

  // Loading states
  const [isGenieLoading, setIsGenieLoading] = useState(false);
  const [isInfusionLoading, setIsInfusionLoading] = useState(false);
  const [isInfusionConfirming, setIsInfusionConfirming] = useState(false);
  const [isInfusionRefining, setIsInfusionRefining] = useState(false);
  const [isModifyLoading, setIsModifyLoading] = useState(false);
  const [isModifyConfirming, setIsModifyConfirming] = useState(false);
  const [isModifyRefining, setIsModifyRefining] = useState(false);
  const [isMetricsLoading, setIsMetricsLoading] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  // Load dashboard by ID
  const handleLoadDashboard = useCallback(async () => {
    if (!dashboardId.trim()) {
      toast.error("Please enter a dashboard ID");
      return;
    }

    setLoadStatus("loading");
    setLoadError(null);
    setDashboard(null);
    // Reset all session states
    setInfusionReasoning(undefined);
    setInfusionDesign(undefined);
    setInfusionSessionId(null);
    setModifyReasoning(undefined);
    setModifySessionId(null);
    setMetricsResult(undefined);
    setMetricsError(undefined);

    try {
      const response = await axios.get(`/api/dashboards/${dashboardId.trim()}`);
      
      setDashboard({
        dashboard_id: response.data.dashboard_id,
        name: response.data.name,
        embed_url: response.data.embed_url,
        dashboard_url: response.data.dashboard_url,
        genie_enabled: response.data.genie_enabled || false,
        serialized_config: response.data.serialized_config,
      });
      setLoadStatus("success");
      toast.success(`Dashboard "${response.data.name}" loaded successfully`);
    } catch (error: unknown) {
      const axiosError = error as { response?: { data?: { detail?: string } }; message?: string };
      const errorMessage =
        axiosError.response?.data?.detail || axiosError.message || "Failed to load dashboard";
      setLoadError(errorMessage);
      setLoadStatus("error");
      toast.error(errorMessage);
    }
  }, [dashboardId]);

  // Handle keyboard submit
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && dashboardId.trim()) {
      handleLoadDashboard();
    }
  };

  // Genie toggle
  const handleGenieToggle = useCallback(
    async (enabled: boolean) => {
      if (!dashboard) return;

      setIsGenieLoading(true);

      try {
        const response = await axios.patch(`/api/dashboards/${dashboard.dashboard_id}/genie`, {
          enabled,
        });
        // Update both genie state and embed_url (with cache-busting) to refresh iframe
        setDashboard((prev) => prev ? { 
          ...prev, 
          genie_enabled: enabled,
          embed_url: response.data.embed_url,
        } : prev);
        toast.success(`Genie ${enabled ? "enabled" : "disabled"}`);
      } catch {
        toast.error("Failed to toggle Genie");
      } finally {
        setIsGenieLoading(false);
      }
    },
    [dashboard]
  );

  // Infusion handlers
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

        // For image mode: auto-confirm immediately without showing preview
        if (mode === "image") {
          await axios.post(`/api/infusion/${response.data.session_id}/confirm`, {
            apply: true,
          });
          toast.success("Design applied successfully!");
          // Reload dashboard to show updated design
          handleLoadDashboard();
          // Don't set reasoning/design - keeps modal in input state
        } else {
          // For prompt mode: show preview with confirm/refine options
          setInfusionSessionId(response.data.session_id);
          setInfusionReasoning(response.data.reasoning);
          setInfusionDesign(response.data.design);
        }
      } catch (error: unknown) {
        const axiosError = error as { response?: { data?: { detail?: string } } };
        toast.error(axiosError.response?.data?.detail || "Failed to apply design");
      } finally {
        setIsInfusionLoading(false);
      }
    },
    [dashboard, handleLoadDashboard]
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
      // Reload dashboard to get updated state
      if (dashboard) {
        handleLoadDashboard();
      }
    } catch {
      toast.error("Failed to apply design");
    } finally {
      setIsInfusionConfirming(false);
    }
  }, [infusionSessionId, dashboard, handleLoadDashboard]);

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
      } catch {
        toast.error("Failed to refine design");
      } finally {
        setIsInfusionRefining(false);
      }
    },
    [infusionSessionId]
  );

  // Modify handlers
  const handleModifySubmit = useCallback(
    async (modifyPrompt: string) => {
      if (!dashboard) return;

      setIsModifyLoading(true);
      setModifyReasoning(undefined);

      try {
        const response = await axios.post("/api/modify", 
          { prompt: modifyPrompt },
          { params: { dashboard_id: dashboard.dashboard_id } }
        );

        setModifySessionId(response.data.session_id);
        setModifyReasoning(response.data.reasoning);
      } catch (error: unknown) {
        const axiosError = error as { response?: { data?: { detail?: string } } };
        toast.error(axiosError.response?.data?.detail || "Failed to analyze modifications");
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
      // Reload dashboard to get updated state
      if (dashboard) {
        handleLoadDashboard();
      }
    } catch {
      toast.error("Failed to apply modifications");
    } finally {
      setIsModifyConfirming(false);
    }
  }, [modifySessionId, dashboard, handleLoadDashboard]);

  const handleModifyRefine = useCallback(
    async (feedback: string) => {
      if (!modifySessionId) return;

      setIsModifyRefining(true);

      try {
        const response = await axios.post(`/api/modify/${modifySessionId}/refine`, {
          feedback,
        });
        setModifyReasoning(response.data.reasoning);
      } catch {
        toast.error("Failed to refine modifications");
      } finally {
        setIsModifyRefining(false);
      }
    },
    [modifySessionId]
  );

  // Metrics discovery handler
  const handleMetricsDiscover = useCallback(async () => {
    if (!dashboard) return;

    setIsMetricsLoading(true);
    setMetricsError(undefined);

    try {
      const response = await axios.get(
        `/api/dashboards/${dashboard.dashboard_id}/metrics-discovery`
      );
      setMetricsResult(response.data);
    } catch (error: unknown) {
      const axiosError = error as { response?: { data?: { detail?: string } }; message?: string };
      const errorMessage =
        axiosError.response?.data?.detail || axiosError.message || "Failed to analyze metrics";
      setMetricsError(errorMessage);
      toast.error(errorMessage);
    } finally {
      setIsMetricsLoading(false);
    }
  }, [dashboard]);

  // Delete handler
  const handleDelete = useCallback(async () => {
    if (!dashboard) return;

    setIsDeleting(true);

    try {
      await axios.delete(`/api/dashboards/${dashboard.dashboard_id}`);
      toast.success("Dashboard deleted");
      setDashboard(null);
      setDashboardId("");
      setLoadStatus("idle");
    } catch {
      toast.error("Failed to delete dashboard");
    } finally {
      setIsDeleting(false);
    }
  }, [dashboard]);

  // Clear and reset
  const handleClear = () => {
    setDashboard(null);
    setDashboardId("");
    setLoadStatus("idle");
    setLoadError(null);
    setInfusionReasoning(undefined);
    setInfusionDesign(undefined);
    setInfusionSessionId(null);
    setModifyReasoning(undefined);
    setModifySessionId(null);
    setMetricsResult(undefined);
    setMetricsError(undefined);
  };

  // Render loaded dashboard view
  if (loadStatus === "success" && dashboard) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">{dashboard.name}</h1>
            <div className="flex items-center gap-2 mt-1">
              <Badge variant="outline" className="text-xs font-mono">
                {dashboard.dashboard_id}
              </Badge>
              <Badge
                variant="secondary"
                className="gap-1 border-green-500/50 text-green-600 dark:text-green-400 bg-green-500/10"
              >
                <CheckCircle2 className="h-3 w-3" />
                Loaded
              </Badge>
            </div>
          </div>
          <Button variant="outline" onClick={handleClear}>
            Load Another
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
          onMetricsDiscover={handleMetricsDiscover}
          onDelete={handleDelete}
          infusionReasoning={infusionReasoning}
          infusionDesign={infusionDesign}
          modifyReasoning={modifyReasoning}
          metricsResult={metricsResult}
          isGenieLoading={isGenieLoading}
          isInfusionLoading={isInfusionLoading}
          isInfusionConfirming={isInfusionConfirming}
          isInfusionRefining={isInfusionRefining}
          isModifyLoading={isModifyLoading}
          isModifyConfirming={isModifyConfirming}
          isModifyRefining={isModifyRefining}
          isMetricsLoading={isMetricsLoading}
          metricsError={metricsError}
          isDeleting={isDeleting}
          showMetricsDiscovery={true}
        />

        {dashboard.embed_url && (
          <DashboardEmbed
            embedUrl={dashboard.embed_url}
            dashboardUrl={dashboard.dashboard_url}
            title={dashboard.name}
            height="700px"
          />
        )}
      </div>
    );
  }

  // Default: Dashboard ID input view
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <FolderOpen className="h-7 w-7" />
          Existing Dashboard
        </h1>
        <p className="text-muted-foreground text-sm mt-1">
          Load and manage an existing dashboard by ID
        </p>
      </div>

      <div className="max-w-2xl">
        <Card>
          <CardHeader className="pb-4">
            <CardTitle className="text-lg flex items-center gap-2">
              <Search className="h-5 w-5" />
              Load Dashboard
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="dashboard-id">Dashboard ID</Label>
              <div className="flex gap-2">
                <Input
                  id="dashboard-id"
                  placeholder="Enter dashboard ID (e.g., 01ef1234567890abcdef1234567890ab)"
                  value={dashboardId}
                  onChange={(e) => setDashboardId(e.target.value)}
                  onKeyDown={handleKeyDown}
                  disabled={loadStatus === "loading"}
                  className="font-mono"
                />
                <Button
                  onClick={handleLoadDashboard}
                  disabled={!dashboardId.trim() || loadStatus === "loading"}
                >
                  {loadStatus === "loading" ? (
                    <>
                      <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                      Loading...
                    </>
                  ) : (
                    <>
                      <Search className="h-4 w-4 mr-2" />
                      Load
                    </>
                  )}
                </Button>
              </div>
              <p className="text-xs text-muted-foreground">
                You can find the dashboard ID in the URL when viewing a dashboard in Databricks
              </p>
            </div>

            {/* Status messages */}
            {loadStatus === "error" && loadError && (
              <Alert variant="destructive">
                <XCircle className="h-4 w-4" />
                <AlertDescription>{loadError}</AlertDescription>
              </Alert>
            )}
          </CardContent>
        </Card>

        {/* Help section */}
        <Card className="mt-4">
          <CardHeader className="pb-3">
            <CardTitle className="text-base flex items-center gap-2">
              <AlertCircle className="h-4 w-4" />
              Where to find the Dashboard ID
            </CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground space-y-2">
            <p>
              The dashboard ID is a unique identifier that can be found in the URL when viewing
              a dashboard in Databricks.
            </p>
            <div className="p-3 rounded bg-muted font-mono text-xs break-all">
              https://your-workspace.databricks.com/dashboardsv3/
              <span className="text-primary font-medium">01ef1234-5678-90ab-cdef-1234567890ab</span>
            </div>
            <p className="pt-2">
              Once loaded, you can:
            </p>
            <ul className="list-disc list-inside space-y-1 ml-2">
              <li>Toggle Genie for natural language queries</li>
              <li>Apply design infusion with images or prompts</li>
              <li>Modify the dashboard using AI</li>
              <li>Discover metrics and insights</li>
              <li>Delete the dashboard</li>
            </ul>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
