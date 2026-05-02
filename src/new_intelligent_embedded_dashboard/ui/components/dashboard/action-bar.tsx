import { useState } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Palette, Pencil, Trash2, Lightbulb } from "lucide-react";
import { GenieToggle } from "./genie-toggle";
import { DeleteConfirmDialog } from "./delete-confirm-dialog";
import { InfusionModal } from "./infusion-modal";
import { ModifyModal } from "./modify-modal";
import { MetricsDiscoveryPanel } from "./metrics-discovery-panel";
import { cn } from "@/lib/utils";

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

interface ActionBarProps {
  dashboardName?: string;
  genieEnabled: boolean;
  onGenieToggle: (enabled: boolean) => void;
  onInfusionSubmit: (mode: "image" | "prompt", content: string) => void;
  onInfusionConfirm: () => void;
  onInfusionRefine: (feedback: string) => void;
  onModifySubmit: (prompt: string) => void;
  onModifyConfirm: () => void;
  onModifyRefine: (feedback: string) => void;
  onMetricsDiscover?: () => void;
  onDelete: () => void;
  infusionReasoning?: string;
  infusionDesign?: DesignExtraction;
  modifyReasoning?: string;
  metricsResult?: MetricsDiscoveryResult;
  isGenieLoading?: boolean;
  isInfusionLoading?: boolean;
  isInfusionConfirming?: boolean;
  isInfusionRefining?: boolean;
  isModifyLoading?: boolean;
  isModifyConfirming?: boolean;
  isModifyRefining?: boolean;
  isMetricsLoading?: boolean;
  metricsError?: string;
  isDeleting?: boolean;
  showMetricsDiscovery?: boolean;
  className?: string;
}

export function ActionBar({
  dashboardName,
  genieEnabled,
  onGenieToggle,
  onInfusionSubmit,
  onInfusionConfirm,
  onInfusionRefine,
  onModifySubmit,
  onModifyConfirm,
  onModifyRefine,
  onMetricsDiscover,
  onDelete,
  infusionReasoning,
  infusionDesign,
  modifyReasoning,
  metricsResult,
  isGenieLoading,
  isInfusionLoading,
  isInfusionConfirming,
  isInfusionRefining,
  isModifyLoading,
  isModifyConfirming,
  isModifyRefining,
  isMetricsLoading,
  metricsError,
  isDeleting,
  showMetricsDiscovery = false,
  className,
}: ActionBarProps) {
  const [showInfusionModal, setShowInfusionModal] = useState(false);
  const [showModifyModal, setShowModifyModal] = useState(false);
  const [showDeleteDialog, setShowDeleteDialog] = useState(false);
  const [showMetricsPanel, setShowMetricsPanel] = useState(false);

  return (
    <>
      <Card className={cn("", className)}>
        <CardContent className="py-3 px-4">
          <div className="flex items-center justify-between flex-wrap gap-3">
            {/* Left: Genie Toggle */}
            <GenieToggle
              enabled={genieEnabled}
              onToggle={onGenieToggle}
              isLoading={isGenieLoading}
            />

            {/* Right: Action Buttons */}
            <div className="flex items-center gap-2">
              {/* Modify button temporarily hidden
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowModifyModal(true)}
                className="gap-1.5"
              >
                <Pencil className="h-4 w-4" />
                Modify
              </Button>
              */}

              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowInfusionModal(true)}
                className="gap-1.5"
              >
                <Palette className="h-4 w-4" />
                Infusion
              </Button>

              {showMetricsDiscovery && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setShowMetricsPanel(true)}
                  className="gap-1.5"
                >
                  <Lightbulb className="h-4 w-4" />
                  Metrics
                </Button>
              )}

              <Separator orientation="vertical" className="h-6" />

              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowDeleteDialog(true)}
                className="gap-1.5 text-destructive hover:text-destructive hover:bg-destructive/10"
              >
                <Trash2 className="h-4 w-4" />
                Delete
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Modals */}
      <InfusionModal
        open={showInfusionModal}
        onOpenChange={setShowInfusionModal}
        onSubmit={onInfusionSubmit}
        onConfirm={() => {
          onInfusionConfirm();
          setShowInfusionModal(false);
        }}
        onRefine={onInfusionRefine}
        reasoning={infusionReasoning}
        design={infusionDesign}
        isLoading={isInfusionLoading}
        isConfirming={isInfusionConfirming}
        isRefining={isInfusionRefining}
      />

      {/* ModifyModal temporarily hidden
      <ModifyModal
        open={showModifyModal}
        onOpenChange={setShowModifyModal}
        onSubmit={onModifySubmit}
        onConfirm={() => {
          onModifyConfirm();
          setShowModifyModal(false);
        }}
        onRefine={onModifyRefine}
        reasoning={modifyReasoning}
        isLoading={isModifyLoading}
        isConfirming={isModifyConfirming}
        isRefining={isModifyRefining}
      />
      */}

      <DeleteConfirmDialog
        open={showDeleteDialog}
        onOpenChange={setShowDeleteDialog}
        onConfirm={() => {
          onDelete();
          setShowDeleteDialog(false);
        }}
        dashboardName={dashboardName}
        isDeleting={isDeleting}
      />

      {showMetricsDiscovery && (
        <MetricsDiscoveryPanel
          open={showMetricsPanel}
          onOpenChange={setShowMetricsPanel}
          onDiscover={() => onMetricsDiscover?.()}
          result={metricsResult}
          isLoading={isMetricsLoading}
          error={metricsError}
        />
      )}
    </>
  );
}
