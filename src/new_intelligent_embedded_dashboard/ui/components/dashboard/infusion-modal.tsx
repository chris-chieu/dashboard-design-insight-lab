import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Palette,
  Image,
  Type,
  Upload,
  Loader2,
  CheckCircle2,
  RefreshCw,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface DesignExtraction {
  canvas_background_color: string;
  widget_background_color: string;
  widget_border_color: string;
  font_color: string;
  visualization_colors: string[];
  font_family: string;
}

interface InfusionModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmit: (mode: "image" | "prompt", content: string) => void;
  onConfirm: () => void;
  onRefine: (feedback: string) => void;
  reasoning?: string;
  design?: DesignExtraction;
  isLoading?: boolean;
  isConfirming?: boolean;
  isRefining?: boolean;
}

export function InfusionModal({
  open,
  onOpenChange,
  onSubmit,
  onConfirm,
  onRefine,
  reasoning,
  design,
  isLoading,
  isConfirming,
  isRefining,
}: InfusionModalProps) {
  const [mode, setMode] = useState<"image" | "prompt">("prompt");
  const [prompt, setPrompt] = useState("");
  const [, setImageFile] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [refineFeedback, setRefineFeedback] = useState("");
  const [showRefineInput, setShowRefineInput] = useState(false);

  const handleImageChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      setImageFile(file);
      const reader = new FileReader();
      reader.onloadend = () => {
        setImagePreview(reader.result as string);
      };
      reader.readAsDataURL(file);
    }
  };

  const handleSubmit = () => {
    if (mode === "image" && imagePreview) {
      onSubmit("image", imagePreview);
    } else if (mode === "prompt" && prompt.trim()) {
      onSubmit("prompt", prompt);
    }
  };

  const handleRefine = () => {
    if (refineFeedback.trim()) {
      onRefine(refineFeedback);
      setRefineFeedback("");
      setShowRefineInput(false);
    }
  };

  const resetForm = () => {
    setPrompt("");
    setImageFile(null);
    setImagePreview(null);
    setRefineFeedback("");
    setShowRefineInput(false);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(isOpen) => {
        if (!isOpen) resetForm();
        onOpenChange(isOpen);
      }}
    >
      <DialogContent className="max-w-2xl max-h-[85vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Palette className="h-5 w-5" />
            Design Infusion
          </DialogTitle>
          <DialogDescription>
            Apply a new design to your dashboard using an image or text prompt
          </DialogDescription>
        </DialogHeader>

        {!reasoning ? (
          // Input Phase
          <div className="space-y-4">
            <Tabs value={mode} onValueChange={(v) => setMode(v as "image" | "prompt")}>
              <TabsList className="grid w-full grid-cols-2">
                <TabsTrigger value="prompt" className="gap-2">
                  <Type className="h-4 w-4" />
                  Text Prompt
                </TabsTrigger>
                <TabsTrigger value="image" className="gap-2">
                  <Image className="h-4 w-4" />
                  Upload Image
                </TabsTrigger>
              </TabsList>

              <TabsContent value="prompt" className="space-y-3 mt-4">
                <Label>Describe your desired design</Label>
                <Textarea
                  placeholder="e.g., Modern, minimalist design with blue accent colors and clean typography"
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  rows={4}
                  className="resize-none"
                />
              </TabsContent>

              <TabsContent value="image" className="space-y-3 mt-4">
                <Label>Upload a design reference image</Label>
                <div
                  className={cn(
                    "border-2 border-dashed rounded-lg p-6 text-center transition-colors",
                    "hover:border-primary/50 cursor-pointer",
                    imagePreview && "border-primary"
                  )}
                >
                  {imagePreview ? (
                    <div className="relative">
                      <img
                        src={imagePreview}
                        alt="Preview"
                        className="max-h-48 mx-auto rounded"
                      />
                      <Button
                        variant="destructive"
                        size="icon"
                        className="absolute top-0 right-0"
                        onClick={(e) => {
                          e.stopPropagation();
                          setImageFile(null);
                          setImagePreview(null);
                        }}
                      >
                        <X className="h-4 w-4" />
                      </Button>
                    </div>
                  ) : (
                    <label className="cursor-pointer block">
                      <Input
                        type="file"
                        accept="image/*"
                        onChange={handleImageChange}
                        className="hidden"
                      />
                      <Upload className="h-10 w-10 mx-auto text-muted-foreground mb-2" />
                      <p className="text-sm text-muted-foreground">
                        Click to upload or drag and drop
                      </p>
                      <p className="text-xs text-muted-foreground mt-1">
                        PNG, JPG, GIF up to 5MB
                      </p>
                    </label>
                  )}
                </div>
              </TabsContent>
            </Tabs>

            <Button
              onClick={handleSubmit}
              disabled={
                isLoading ||
                (mode === "prompt" && !prompt.trim()) ||
                (mode === "image" && !imagePreview)
              }
              className="w-full"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  <Palette className="h-4 w-4 mr-2" />
                  Generate Design
                </>
              )}
            </Button>
          </div>
        ) : (
          // Reasoning Phase
          <ScrollArea className="flex-1 pr-4">
            <div className="space-y-4">
              {/* Design Preview */}
              {design && (
                <Card>
                  <CardContent className="pt-4 space-y-3">
                    <p className="text-sm font-medium">Proposed Colors</p>
                    <div className="flex gap-2 flex-wrap">
                      <div className="flex items-center gap-2">
                        <div
                          className="w-6 h-6 rounded border"
                          style={{ backgroundColor: design.canvas_background_color }}
                        />
                        <span className="text-xs">Canvas</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <div
                          className="w-6 h-6 rounded border"
                          style={{ backgroundColor: design.widget_background_color }}
                        />
                        <span className="text-xs">Widget</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <div
                          className="w-6 h-6 rounded border"
                          style={{ backgroundColor: design.font_color }}
                        />
                        <span className="text-xs">Text</span>
                      </div>
                    </div>
                    <div className="flex gap-1">
                      {design.visualization_colors.slice(0, 8).map((color, i) => (
                        <div
                          key={i}
                          className="w-6 h-6 rounded"
                          style={{ backgroundColor: color }}
                          title={color}
                        />
                      ))}
                    </div>
                  </CardContent>
                </Card>
              )}

              {/* Reasoning */}
              <div className="space-y-2">
                <p className="text-sm font-medium">AI Reasoning</p>
                <div className="rounded-md border bg-muted/30 p-3">
                  <pre className="whitespace-pre-wrap text-sm font-sans">
                    {reasoning}
                  </pre>
                </div>
              </div>

              {/* Refine Input */}
              {showRefineInput && (
                <div className="space-y-2">
                  <Textarea
                    placeholder="Provide feedback to refine the design..."
                    value={refineFeedback}
                    onChange={(e) => setRefineFeedback(e.target.value)}
                    rows={3}
                    className="resize-none"
                  />
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      onClick={handleRefine}
                      disabled={!refineFeedback.trim() || isRefining}
                    >
                      {isRefining && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                      Send
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setShowRefineInput(false)}
                    >
                      Cancel
                    </Button>
                  </div>
                </div>
              )}

              {/* Actions */}
              <div className="flex gap-2">
                <Button
                  onClick={onConfirm}
                  disabled={isConfirming || isRefining}
                  className="flex-1"
                >
                  {isConfirming ? (
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4 mr-2" />
                  )}
                  Apply Design
                </Button>
                <Button
                  variant="outline"
                  onClick={() => setShowRefineInput(!showRefineInput)}
                  disabled={isConfirming || isRefining}
                  className="flex-1"
                >
                  <RefreshCw className="h-4 w-4 mr-2" />
                  Refine
                </Button>
              </div>
            </div>
          </ScrollArea>
        )}
      </DialogContent>
    </Dialog>
  );
}
