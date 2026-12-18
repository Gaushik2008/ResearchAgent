"use client";

import { api } from "@/lib/api";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown, ChevronUp, Search, Filter, Download, Info } from "lucide-react";
import { cn } from "@/lib/utils";

interface EvidenceNode {
  id: string;
  type: "source" | "evidence" | "claim" | "finding" | "report_section";
  label: string;
  data: Record<string, unknown>;
}

interface EvidenceEdge {
  id: string;
  source: string;
  target: string;
  type: "supports" | "contradicts" | "related_to" | "derived_from" | "cites";
  label: string;
}

interface EvidenceGraphData {
  nodes: Record<string, EvidenceNode>;
  edges: EvidenceEdge[];
}

interface EvidenceGraphVisualizationProps {
  runId: string;
  initialData?: EvidenceGraphData;
}

const NODE_COLORS: Record<string, string> = {
  source: "bg-blue-500",
  evidence: "bg-green-500",
  claim: "bg-purple-500",
  finding: "bg-orange-500",
  report_section: "bg-red-500",
};

const NODE_LABELS: Record<string, string> = {
  source: "Source",
  evidence: "Evidence",
  claim: "Claim",
  finding: "Finding",
  report_section: "Report Section",
};

const EDGE_COLORS: Record<string, string> = {
  supports: "text-green-600",
  contradicts: "text-red-600",
  related_to: "text-gray-500",
  derived_from: "text-blue-600",
  cites: "text-purple-600",
};

const EDGE_LABELS: Record<string, string> = {
  supports: "supports",
  contradicts: "contradicts",
  related_to: "related to",
  derived_from: "derived from",
  cites: "cites",
};

export function EvidenceGraphVisualization({ runId, initialData }: EvidenceGraphVisualizationProps) {
  const [data, setData] = useState<EvidenceGraphData | null>(initialData ?? null);
  const [loading, setLoading] = useState(!initialData);
  const [error, setError] = useState<string | null>(null);
  const [filterType, setFilterType] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedNodes, setExpandedNodes] = useState<Set<string>>(new Set());
  const [selectedNode, setSelectedNode] = useState<EvidenceNode | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const fetchData = useCallback(async (signal?: AbortSignal) => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.getEvidenceGraph(runId);
      if (!signal?.aborted) setData(result);
    } catch (err) {
      if (!signal?.aborted) setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [runId]);

  useEffect(() => {
    if (initialData) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => void fetchData(controller.signal), 0);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [initialData, fetchData]);

  const filteredNodes = data
    ? Object.values(data.nodes).filter((node) => {
        if (filterType !== "all" && node.type !== filterType) return false;
        if (searchQuery) {
          const query = searchQuery.toLowerCase();
          return (
            node.label.toLowerCase().includes(query) ||
            JSON.stringify(node.data).toLowerCase().includes(query)
          );
        }
        return true;
      })
    : [];

  const nodeTypes = data ? [...new Set(Object.values(data.nodes).map((n) => n.type))] : [];

  const toggleNode = (nodeId: string) => {
    setExpandedNodes((prev) => {
      const next = new Set(prev);
      if (next.has(nodeId)) next.delete(nodeId);
      else next.add(nodeId);
      return next;
    });
  };

  const handleDownload = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `evidence-graph-${runId}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="text-center py-8 text-destructive">
        <p>Error loading evidence graph: {error}</p>
        <button onClick={() => void fetchData()} className="mt-2 text-sm underline">
          Retry
        </button>
      </div>
    );
  }

  if (!data || Object.keys(data.nodes).length === 0) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        <Info className="mx-auto h-8 w-8 mb-2" />
        <p>No evidence graph data available for this research run.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4" ref={containerRef}>
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            placeholder="Search nodes..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-4 py-2 text-sm border border-input bg-background rounded-md focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
        <select
          value={filterType}
          onChange={(e) => setFilterType(e.target.value)}
          className="px-3 py-2 text-sm border border-input bg-background rounded-md focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <option value="all">All Types</option>
          {nodeTypes.map((type) => (
            <option key={type} value={type}>
              {NODE_LABELS[type] ?? type}
            </option>
          ))}
        </select>
        <button
          onClick={handleDownload}
          className="flex items-center gap-2 px-3 py-2 text-sm border border-input bg-background rounded-md hover:bg-accent transition-colors"
        >
          <Download className="h-4 w-4" />
          Export JSON
        </button>
      </div>

      {/* Legend */}
      <div className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
        {nodeTypes.map((type) => (
          <span key={type} className="flex items-center gap-1">
            <span className={cn("w-3 h-3 rounded", NODE_COLORS[type])} />
            {NODE_LABELS[type] ?? type}
          </span>
        ))}
        <Separator className="h-4 mx-2" />
        {Object.entries(EDGE_LABELS).map(([key, label]) => (
          <span key={key} className={cn("flex items-center gap-1", EDGE_COLORS[key])}>
            <span>—</span>
            {label}
          </span>
        ))}
      </div>

      {/* Graph Visualization */}
      <div className="relative overflow-auto border border-border rounded-lg bg-background p-4 min-h-[400px]">
        {/* Simple force-directed layout using CSS Grid for now */}
        <div className="relative min-h-[400px]">
          {/* Nodes */}
          <div className="space-y-2">
            {filteredNodes.map((node) => {
              const isExpanded = expandedNodes.has(node.id);
              const connectedEdges = data.edges.filter(
                (e) => e.source === node.id || e.target === node.id
              );
              const connectedNodeIds = new Set(
                connectedEdges.flatMap((e) => [e.source, e.target])
              );

              return (
                <div
                  key={node.id}
                  className={cn(
                    "group relative pl-4 border-l-2 transition-colors",
                    NODE_COLORS[node.type].replace("bg-", "border-")
                  )}
                >
                  <button
                    onClick={() => {
                      toggleNode(node.id);
                      setSelectedNode(node);
                    }}
                    className="flex items-center gap-2 w-full px-3 py-2 text-left hover:bg-accent rounded-r-lg transition-colors"
                  >
                    <span className={cn("w-3 h-3 rounded-full flex-shrink-0", NODE_COLORS[node.type])} />
                    <span className="font-medium text-sm">{node.label}</span>
                    <span className="text-xs text-muted-foreground ml-auto">
                      {NODE_LABELS[node.type] ?? node.type}
                    </span>
                    {connectedEdges.length > 0 && (
                      <span
                        className={cn(
                          "transition-transform",
                          isExpanded ? "rotate-180" : ""
                        )}
                      >
                        <ChevronDown className="h-4 w-4" />
                      </span>
                    )}
                  </button>

                  {isExpanded && (
                    <div className="pl-4 mt-2 space-y-1 border-l border-border/50">
                      {/* Node Data */}
                      <div className="text-xs text-muted-foreground font-mono bg-muted p-2 rounded">
                        {JSON.stringify(node.data, null, 2)}
                      </div>

                      {/* Connected Edges */}
                      {connectedEdges.length > 0 && (
                        <div className="space-y-1">
                          <div className="text-xs font-medium text-muted-foreground">
                            Connections ({connectedEdges.length})
                          </div>
                          {connectedEdges.map((edge) => (
                            <div
                              key={edge.id}
                              className={cn(
                                "flex items-center gap-2 text-xs pl-2",
                                EDGE_COLORS[edge.type]
                              )}
                            >
                              <span>▸</span>
                              <span>{EDGE_LABELS[edge.type]}</span>
                              <span className="text-muted-foreground">
                                {edge.source === node.id ? "→" : "←"}
                              </span>
                              <button
                                onClick={(e) => {
                                  e.stopPropagation();
                                  const targetNode = data.nodes[
                                    edge.source === node.id ? edge.target : edge.source
                                  ];
                                  if (targetNode) setSelectedNode(targetNode);
                                }}
                                className="text-muted-foreground hover:text-foreground underline"
                              >
                                {data.nodes[edge.source === node.id ? edge.target : edge.source]?.label ??
                                  "Unknown"}
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Node Detail Panel */}
      {selectedNode && (
        <div className="border border-border rounded-lg bg-card p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <span className={cn("w-3 h-3 rounded-full", NODE_COLORS[selectedNode.type])} />
              <h4 className="font-medium">{selectedNode.label}</h4>
              <Badge variant="outline" className="text-xs">
                {NODE_LABELS[selectedNode.type] ?? selectedNode.type}
              </Badge>
            </div>
            <button
              onClick={() => setSelectedNode(null)}
              className="text-muted-foreground hover:text-foreground"
            >
              <ChevronUp className="h-4 w-4" />
            </button>
          </div>
          <div className="text-sm font-mono bg-muted p-3 rounded max-h-64 overflow-auto">
            {JSON.stringify(selectedNode.data, null, 2)}
          </div>
        </div>
      )}

      {/* Stats */}
      <div className="flex flex-wrap items-center gap-4 text-sm text-muted-foreground">
        <span>Nodes: {Object.keys(data.nodes).length} ({filteredNodes.length} filtered)</span>
        <span>Edges: {data.edges.length}</span>
        <span>Types: {nodeTypes.length}</span>
      </div>
    </div>
  );
}

function Separator({ className }: { className?: string }) {
  return <div className={cn("w-px bg-border", className)} />;
}

function Badge({ children, variant = "default", className }: { children: React.ReactNode; variant?: string; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium transition-colors",
        variant === "outline"
          ? "border border-input bg-background hover:bg-accent"
          : "bg-primary text-primary-foreground hover:bg-primary/90",
        className
      )}
    >
      {children}
    </span>
  );
}