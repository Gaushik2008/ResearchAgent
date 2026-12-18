"use client";

import { api } from "@/lib/api";
import React, { useCallback, useEffect, useState } from "react";
import { ChevronDown, ChevronUp, AlertTriangle, AlertCircle, Download, Filter, Search, Zap, GitBranch, Users, Calendar, Type, Ruler, Lightbulb, HelpCircle } from "lucide-react";
import { cn } from "@/lib/utils";

interface ContradictionAnalysis {
  contradiction_id: string;
  description: string;
  claim_ids: string[];
  evidence_ids: string[];
  severity: "low" | "medium" | "high" | "critical";
  contradiction_type: "methodological" | "dataset" | "population" | "temporal" | "definitional" | "unit" | "assumption" | "genuine";
  explanation: string;
  resolution: string | null;
  unresolved_reason: string | null;
}

interface ContradictionEngineData {
  contradictions: ContradictionAnalysis[];
}

interface ContradictionEngineVisualizationProps {
  runId: string;
  initialData?: ContradictionEngineData;
}

const TYPE_CONFIG: Record<string, { label: string; icon: React.ReactNode; color: string; description: string }> = {
  methodological: {
    label: "Methodological",
    icon: <Zap className="h-4 w-4" />,
    color: "text-purple-600 bg-purple-100",
    description: "Differences in research methods, study design, or analytical approaches"
  },
  dataset: {
    label: "Dataset",
    icon: <GitBranch className="h-4 w-4" />,
    color: "text-blue-600 bg-blue-100",
    description: "Different datasets, data sources, or data collection procedures used"
  },
  population: {
    label: "Population",
    icon: <Users className="h-4 w-4" />,
    color: "text-green-600 bg-green-100",
    description: "Different study populations, samples, or demographic groups examined"
  },
  temporal: {
    label: "Temporal",
    icon: <Calendar className="h-4 w-4" />,
    color: "text-orange-600 bg-orange-100",
    description: "Studies conducted at different time periods with potentially different contexts"
  },
  definitional: {
    label: "Definitional",
    icon: <Type className="h-4 w-4" />,
    color: "text-pink-600 bg-pink-100",
    description: "Different definitions, operationalizations, or conceptualizations of constructs"
  },
  unit: {
    label: "Unit/Measurement",
    icon: <Ruler className="h-4 w-4" />,
    color: "text-cyan-600 bg-cyan-100",
    description: "Different units of measurement, scales, or quantification methods"
  },
  assumption: {
    label: "Assumption",
    icon: <Lightbulb className="h-4 w-4" />,
    color: "text-indigo-600 bg-indigo-100",
    description: "Different underlying assumptions, theoretical frameworks, or premises"
  },
  genuine: {
    label: "Genuine Conflict",
    icon: <AlertTriangle className="h-4 w-4" />,
    color: "text-red-600 bg-red-100",
    description: "Authentic disagreement that cannot be explained by methodological differences"
  },
};

const SEVERITY_CONFIG: Record<string, { label: string; color: string; icon: React.ReactNode }> = {
  low: { label: "Low", color: "text-green-600 bg-green-100", icon: <AlertCircle className="h-3 w-3" /> },
  medium: { label: "Medium", color: "text-yellow-600 bg-yellow-100", icon: <AlertTriangle className="h-3 w-3" /> },
  high: { label: "High", color: "text-orange-600 bg-orange-100", icon: <AlertTriangle className="h-3 w-3" /> },
  critical: { label: "Critical", color: "text-red-600 bg-red-100", icon: <AlertCircle className="h-3 w-3" /> },
};

export function ContradictionEngineVisualization({ runId, initialData }: ContradictionEngineVisualizationProps) {
  const [data, setData] = useState<ContradictionEngineData | null>(initialData ?? null);
  const [loading, setLoading] = useState(!initialData);
  const [error, setError] = useState<string | null>(null);
  const [filterType, setFilterType] = useState<string>("all");
  const [filterSeverity, setFilterSeverity] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedItems, setExpandedItems] = useState<Set<string>>(new Set());
  const [selectedContradiction, setSelectedContradiction] = useState<ContradictionAnalysis | null>(null);

  const fetchData = useCallback(async (signal?: AbortSignal) => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.getContradictions(runId);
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

  const filteredContradictions = data
    ? data.contradictions.filter((c) => {
        if (filterType !== "all" && c.contradiction_type !== filterType) return false;
        if (filterSeverity !== "all" && c.severity !== filterSeverity) return false;
        if (searchQuery) {
          const query = searchQuery.toLowerCase();
          return (
            c.description.toLowerCase().includes(query) ||
            c.explanation.toLowerCase().includes(query) ||
            c.claim_ids.some((id) => id.toLowerCase().includes(query))
          );
        }
        return true;
      })
    : [];

  const types = data ? [...new Set(data.contradictions.map((c) => c.contradiction_type))] : [];
  const severities = data ? [...new Set(data.contradictions.map((c) => c.severity))] : [];

  const toggleExpanded = (id: string) => {
    setExpandedItems((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleDownload = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `contradictions-${runId}.json`;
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
        <p>Error loading contradictions: {error}</p>
        <button onClick={() => void fetchData()} className="mt-2 text-sm underline">
          Retry
        </button>
      </div>
    );
  }

  if (!data || data.contradictions.length === 0) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        <HelpCircle className="mx-auto h-8 w-8 mb-2" />
        <p>No contradictions detected in this research run.</p>
        <p className="text-sm mt-1">This indicates consistent findings across sources.</p>
      </div>
    );
  }

  const typeCounts = data.contradictions.reduce((acc, c) => {
    acc[c.contradiction_type] = (acc[c.contradiction_type] || 0) + 1;
    return acc;
  }, {} as Record<string, number>);

  const severityCounts = data.contradictions.reduce((acc, c) => {
    acc[c.severity] = (acc[c.severity] || 0) + 1;
    return acc;
  }, {} as Record<string, number>);

  return (
    <div className="space-y-4">
      {/* Summary Stats */}
      <div className="grid gap-4 sm:grid-cols-4">
        <div className="p-4 bg-card border border-border rounded-lg">
          <div className="text-3xl font-bold">{data.contradictions.length}</div>
          <div className="text-sm text-muted-foreground">Total Contradictions</div>
        </div>
        <div className="p-4 bg-card border border-border rounded-lg">
          <div className="text-3xl font-bold text-red-600">
            {severityCounts.critical ?? 0}
          </div>
          <div className="text-sm text-muted-foreground">Critical</div>
        </div>
        <div className="p-4 bg-card border border-border rounded-lg">
          <div className="text-3xl font-bold text-orange-600">
            {severityCounts.high ?? 0}
          </div>
          <div className="text-sm text-muted-foreground">High</div>
        </div>
        <div className="p-4 bg-card border border-border rounded-lg">
          <div className="text-3xl font-bold text-yellow-600">
            {severityCounts.medium ?? 0}
          </div>
          <div className="text-sm text-muted-foreground">Medium</div>
        </div>
      </div>

      {/* Type Distribution */}
      <div className="p-4 bg-card border border-border rounded-lg">
        <h4 className="font-medium mb-3">Contradiction Types</h4>
        <div className="flex flex-wrap gap-2">
          {Object.entries(TYPE_CONFIG).map(([key, config]) => (
            <span
              key={key}
              className={cn(
                "px-3 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer",
                filterType === key
                  ? config.color.replace("100", "600").replace("text-", "bg-").replace("bg-", "text-white ")
                  : config.color
              )}
              onClick={() => setFilterType(filterType === key ? "all" : key)}
            >
              {config.icon}
              <span className="ml-1">{config.label}</span>
              <span className={cn("ml-1 px-1.5 py-0.5 rounded-full text-[10px]", filterType === key ? "bg-white/30" : "bg-white/50")}>
                {typeCounts[key] ?? 0}
              </span>
            </span>
          ))}
        </div>
      </div>

      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            placeholder="Search contradictions..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-4 py-2 text-sm border border-input bg-background rounded-md focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
        <select
          value={filterSeverity}
          onChange={(e) => setFilterSeverity(e.target.value)}
          className="px-3 py-2 text-sm border border-input bg-background rounded-md focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <option value="all">All Severities</option>
          {["critical", "high", "medium", "low"].map((s) => (
            <option key={s} value={s}>
              {SEVERITY_CONFIG[s].label}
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

      {/* Contradictions List */}
      <div className="space-y-3">
        {filteredContradictions.map((contradiction) => {
          const isExpanded = expandedItems.has(contradiction.contradiction_id);
          const typeConfig = TYPE_CONFIG[contradiction.contradiction_type];
          const severityConfig = SEVERITY_CONFIG[contradiction.severity];

          return (
            <div
              key={contradiction.contradiction_id}
              className="border border-border rounded-lg bg-card overflow-hidden"
            >
              {/* Header */}
              <button
                onClick={() => {
                  toggleExpanded(contradiction.contradiction_id);
                  setSelectedContradiction(contradiction);
                }}
                className="w-full p-4 flex items-start gap-3 text-left hover:bg-accent/50 transition-colors"
              >
                <div className={cn("flex-shrink-0 w-10 h-10 rounded-lg flex items-center justify-center", typeConfig.color)}>
                  {typeConfig.icon}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <span className={cn("px-2 py-0.5 rounded-full text-xs font-medium", typeConfig.color)}>
                      {typeConfig.label}
                    </span>
                    <span className={cn("px-2 py-0.5 rounded-full text-xs font-medium", severityConfig.color)}>
                      {severityConfig.label}
                    </span>
                  </div>
                  <p className="font-medium text-sm">{contradiction.description}</p>
                  <div className="flex flex-wrap items-center gap-2 mt-1 text-xs text-muted-foreground">
                    <span>Claims: {contradiction.claim_ids.length}</span>
                    <span>Evidence: {contradiction.evidence_ids.length}</span>
                  </div>
                </div>
                <ChevronDown
                  className={cn("h-4 w-4 text-muted-foreground transition-transform mt-1", isExpanded && "rotate-180")}
                />
              </button>

              {/* Expanded Content */}
              {isExpanded && (
                <div className="border-t border-border p-4 space-y-4 bg-muted/30">
                  {/* Explanation */}
                  <div>
                    <h5 className="font-medium text-sm mb-2 flex items-center gap-2">
                      <Info className="h-4 w-4" />
                      Explanation
                    </h5>
                    <p className="text-sm text-muted-foreground">{contradiction.explanation}</p>
                    <p className="text-xs text-muted-foreground/70 mt-1 italic">
                      Type: {typeConfig.description}
                    </p>
                  </div>

                  {/* Resolution */}
                  {contradiction.resolution && (
                    <div className="p-3 bg-green-50 border border-green-200 rounded-lg">
                      <h5 className="font-medium text-sm mb-1 flex items-center gap-2 text-green-800">
                        <CheckCircle className="h-4 w-4" />
                        Resolution
                      </h5>
                      <p className="text-sm text-green-700">{contradiction.resolution}</p>
                    </div>
                  )}

                  {/* Unresolved Reason */}
                  {contradiction.unresolved_reason && !contradiction.resolution && (
                    <div className="p-3 bg-yellow-50 border border-yellow-200 rounded-lg">
                      <h5 className="font-medium text-sm mb-1 flex items-center gap-2 text-yellow-800">
                        <AlertTriangle className="h-4 w-4" />
                        Unresolved
                      </h5>
                      <p className="text-sm text-yellow-700">{contradiction.unresolved_reason}</p>
                    </div>
                  )}

                  {/* Linked Claims & Evidence */}
                  <div className="grid gap-4 sm:grid-cols-2">
                    {contradiction.claim_ids.length > 0 && (
                      <div>
                        <h5 className="font-medium text-sm mb-2">Linked Claims ({contradiction.claim_ids.length})</h5>
                        <div className="space-y-1 max-h-40 overflow-auto">
                          {contradiction.claim_ids.map((claimId, i) => (
                            <div key={i} className="text-sm text-muted-foreground font-mono bg-background p-2 rounded border">
                              {claimId}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    {contradiction.evidence_ids.length > 0 && (
                      <div>
                        <h5 className="font-medium text-sm mb-2">Linked Evidence ({contradiction.evidence_ids.length})</h5>
                        <div className="space-y-1 max-h-40 overflow-auto">
                          {contradiction.evidence_ids.map((evidenceId, i) => (
                            <div key={i} className="text-sm text-muted-foreground font-mono bg-background p-2 rounded border">
                              {evidenceId}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {filteredContradictions.length === 0 && data && (
        <div className="text-center py-8 text-muted-foreground">
          <Filter className="mx-auto h-8 w-8 mb-2" />
          <p>No contradictions match the current filters.</p>
        </div>
      )}
    </div>
  );
}

function Info({ className }: { className?: string }) {
  return (
    <svg className={className} fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <circle cx="12" cy="12" r="10" strokeWidth="2" />
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 16v-4M12 8h.01" />
    </svg>
  );
}

function CheckCircle({ className }: { className?: string }) {
  return (
    <svg className={className} fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>
  );
}