import { useState } from "react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { ChevronDown, ChevronRight, Info, Columns3, Activity } from "lucide-react";
import { cn } from "@/lib/utils";

interface ColumnInfo {
  name: string;
  data_type: string;
  comment?: string | null;
  is_measure?: boolean;
}

interface TableMetadataPanelProps {
  catalog: string;
  schema: string;
  table: string;
  description?: string | null;
  columns: ColumnInfo[];
  isMetricView?: boolean;
  className?: string;
}

export function TableMetadataPanel({
  catalog,
  schema,
  table,
  description,
  columns,
  isMetricView,
  className,
}: TableMetadataPanelProps) {
  const [isOpen, setIsOpen] = useState(true);
  const [showAllColumns, setShowAllColumns] = useState(false);

  const displayedColumns = showAllColumns ? columns : columns.slice(0, 10);
  const hasMoreColumns = columns.length > 10;

  return (
    <Card className={cn("overflow-hidden", className)}>
      <Collapsible open={isOpen} onOpenChange={setIsOpen}>
        <CollapsibleTrigger asChild>
          <CardHeader className="cursor-pointer hover:bg-accent/50 transition-colors pb-4">
            <CardTitle className="text-lg flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Info className="h-5 w-5" />
                Table Metadata
                {isMetricView && (
                  <Badge variant="secondary" className="gap-1">
                    <Activity className="h-3 w-3" />
                    Metric View
                  </Badge>
                )}
              </div>
              {isOpen ? (
                <ChevronDown className="h-5 w-5 text-muted-foreground" />
              ) : (
                <ChevronRight className="h-5 w-5 text-muted-foreground" />
              )}
            </CardTitle>
          </CardHeader>
        </CollapsibleTrigger>
        <CollapsibleContent>
          <CardContent className="pt-0 space-y-4">
            {/* Table Info */}
            <div className="space-y-2">
              <p className="text-sm">
                <span className="text-muted-foreground">Full name: </span>
                <code className="bg-muted px-1.5 py-0.5 rounded text-sm">
                  {catalog}.{schema}.{table}
                </code>
              </p>
              {description && (
                <p className="text-sm">
                  <span className="text-muted-foreground">Description: </span>
                  {description}
                </p>
              )}
            </div>

            {/* Columns */}
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Columns3 className="h-4 w-4 text-muted-foreground" />
                Columns ({columns.length})
              </div>
              <ScrollArea className={cn("rounded-md border", hasMoreColumns && !showAllColumns ? "h-80" : "max-h-96")}>
                <table className="w-full text-sm">
                  <thead className="sticky top-0 bg-muted/80 backdrop-blur">
                    <tr className="border-b">
                      <th className="text-left py-2 px-3 font-medium">Name</th>
                      <th className="text-left py-2 px-3 font-medium">Type</th>
                      <th className="text-left py-2 px-3 font-medium">Description</th>
                    </tr>
                  </thead>
                  <tbody>
                    {displayedColumns.map((col) => (
                      <tr
                        key={col.name}
                        className={cn(
                          "border-b last:border-0 hover:bg-muted/50 transition-colors",
                          col.is_measure && "bg-blue-50/50 dark:bg-blue-950/20"
                        )}
                      >
                        <td className="py-2 px-3">
                          <div className="flex items-center gap-2">
                            <code className="text-xs bg-muted px-1 rounded">
                              {col.name}
                            </code>
                            {col.is_measure && (
                              <Badge variant="outline" className="text-[10px] h-4 px-1">
                                MEASURE
                              </Badge>
                            )}
                          </div>
                        </td>
                        <td className="py-2 px-3">
                          <span className="text-muted-foreground text-xs font-mono">
                            {col.data_type}
                          </span>
                        </td>
                        <td className="py-2 px-3 text-muted-foreground text-xs">
                          {col.comment || "-"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </ScrollArea>
              {hasMoreColumns && (
                <button
                  onClick={() => setShowAllColumns(!showAllColumns)}
                  className="text-sm text-primary hover:underline"
                >
                  {showAllColumns
                    ? "Show fewer columns"
                    : `Show all ${columns.length} columns`}
                </button>
              )}
            </div>
          </CardContent>
        </CollapsibleContent>
      </Collapsible>
    </Card>
  );
}
