import { useState } from "react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table2, Database, FolderOpen, Loader2, Search } from "lucide-react";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";

interface TableInfo {
  catalog: string;
  schema: string;
  table: string;
  table_type?: string;
  user_has_permission?: boolean;
}

interface TableSelectorProps {
  catalogs: string[];
  onCatalogChange: (catalog: string) => void;
  schemas: string[];
  onSchemaChange: (schema: string) => void;
  tables: TableInfo[];
  onTableSelect: (table: TableInfo) => void;
  selectedCatalog: string;
  selectedSchema: string;
  selectedTable: TableInfo | null;
  isLoadingCatalogs?: boolean;
  isLoadingSchemas?: boolean;
  isLoadingTables?: boolean;
}

export function TableSelector({
  catalogs,
  onCatalogChange,
  schemas,
  onSchemaChange,
  tables,
  onTableSelect,
  selectedCatalog,
  selectedSchema,
  selectedTable,
  isLoadingCatalogs,
  isLoadingSchemas,
  isLoadingTables,
}: TableSelectorProps) {
  const [tableSearch, setTableSearch] = useState("");

  const filteredTables = tables.filter((t) =>
    t.table.toLowerCase().includes(tableSearch.toLowerCase())
  );

  return (
    <Card>
      <CardHeader className="pb-4">
        <CardTitle className="text-lg flex items-center gap-2">
          <Table2 className="h-5 w-5" />
          Select Data Source
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Catalog Selector */}
        <div className="space-y-2">
          <Label className="flex items-center gap-2 text-sm font-medium">
            <Database className="h-4 w-4 text-muted-foreground" />
            Catalog
          </Label>
          <Select
            value={selectedCatalog}
            onValueChange={onCatalogChange}
            disabled={isLoadingCatalogs}
          >
            <SelectTrigger className="w-full">
              {isLoadingCatalogs ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <SelectValue placeholder="Select a catalog" />
              )}
            </SelectTrigger>
            <SelectContent>
              {catalogs.map((catalog) => (
                <SelectItem key={catalog} value={catalog}>
                  {catalog}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {/* Schema Selector */}
        <div className="space-y-2">
          <Label className="flex items-center gap-2 text-sm font-medium">
            <FolderOpen className="h-4 w-4 text-muted-foreground" />
            Schema
          </Label>
          <Select
            value={selectedSchema}
            onValueChange={onSchemaChange}
            disabled={!selectedCatalog || isLoadingSchemas}
          >
            <SelectTrigger className="w-full">
              {isLoadingSchemas ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <SelectValue placeholder="Select a schema" />
              )}
            </SelectTrigger>
            <SelectContent>
              {schemas.map((schema) => (
                <SelectItem key={schema} value={schema}>
                  {schema}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {/* Table List */}
        {selectedCatalog && selectedSchema && (
          <div className="space-y-2">
            <Label className="flex items-center gap-2 text-sm font-medium">
              <Table2 className="h-4 w-4 text-muted-foreground" />
              Table
            </Label>
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search tables..."
                value={tableSearch}
                onChange={(e) => setTableSearch(e.target.value)}
                className="pl-9"
              />
            </div>
            <ScrollArea className="h-48 rounded-md border">
              {isLoadingTables ? (
                <div className="flex items-center justify-center h-full py-8">
                  <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                </div>
              ) : filteredTables.length === 0 ? (
                <div className="flex items-center justify-center h-full py-8 text-muted-foreground text-sm">
                  {tableSearch ? "No tables match your search" : "No tables found"}
                </div>
              ) : (
                <div className="p-2 space-y-1">
                  {filteredTables.map((table) => (
                    <button
                      key={table.table}
                      onClick={() => onTableSelect(table)}
                      className={cn(
                        "w-full text-left px-3 py-2 rounded-md text-sm transition-colors",
                        "hover:bg-accent hover:text-accent-foreground",
                        selectedTable?.table === table.table &&
                          "bg-accent text-accent-foreground"
                      )}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-medium truncate">{table.table}</span>
                        {table.table_type && (
                          <span className="text-xs text-muted-foreground ml-2">
                            {table.table_type}
                          </span>
                        )}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </ScrollArea>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
