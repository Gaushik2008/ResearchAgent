"use client";

import { api } from "@/lib/api";
import React, { useCallback, useEffect, useState } from "react";
import { ChevronDown, ChevronUp, AlertCircle, CheckCircle, Clock, Download, Filter, Search, BarChart2 } from "lucide-react";
import { cn } from "@/lib/utils";

interface SubquestionCoverage {
  subquestion_id: string;
  question: string;
  status: "not_started" | "in_progress" | "partial" | "complete" | "blocked";
  assigned_agents: string[];
  sources_collected: number;
  supporting_evidence_count: number;
  contradicting_evidence_count: number;
  unanswered_aspects: string[];
  coverage_score: number;
  limitations: string[];
}

interface CoverageMapData {
  subquestions: SubquestionCoverage[];
  overall_coverage: number;
  evidence_gaps: string[];
  unanswered_questions: string[];
}

interface CoverageMapVisualizationProps {
  runId: string;
  initialData?: CoverageMapData;
}

const STATUS_CONFIG: Record<string, { label: string; color: string; icon: React.ReactNode }> = {
  not_started: { label: "Not Started", color: "text-gray-500 bg-gray-100", icon: <Clock className="h-3 w-3" /> },
  in_progress: { label: "In Progress", color: "text-blue-600 bg-blue-100", icon: <div className="animate-spin h-3 w-3 border-2 border-blue-600 border-t-transparent rounded-full" /> },
  partial: { label: "Partial", color: "text-yellow-600 bg-yellow-100", icon: <BarChart2 className="h-3 w-3" /> },
  complete: { label: "Complete", color: "text-green-600 bg-green-100", icon: <CheckCircle className="h-3 w-3" /> },
  blocked: { label: "Blocked", color: "text-red-600 bg-red-100", icon: <AlertCircle className="h-3 w-3" /> },
};

const AGENT_COLORS: Record<string, string> = {
  web_researcher: "bg-blue-100 text-blue-700",
  academic_researcher: "bg-purple-100 text-purple-700",
  data_researcher: "bg-green-100 text-green-700",
  source_verifier: "bg-orange-100 text-orange-700",
  evidence_analyst: "bg-red-100 text-red-700",
  report_writer: "bg-indigo-100 text-indigo-700",
  critic: "bg-pink-100 text-pink-700",
};

export function CoverageMapVisualization({ runId, initialData }: CoverageMapVisualizationProps) {
  const [data, setData] = useState<CoverageMapData | null>(initialData ?? null);
  const [loading, setLoading] = useState(!initialData);
  const [error, setError] = useState<string | null>(null);
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedItems, setExpandedItems] = useState<Set<string>>(new Set());

  const fetchData = useCallback(async (signal?: AbortSignal) => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.getCoverageMap(runId);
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

  const filteredSubquestions = data
    ? data.subquestions.filter((sq) => {
        if (filterStatus !== "all" && sq.status !== filterStatus) return false;
        if (searchQuery) {
          const query = searchQuery.toLowerCase();
          return sq.question.toLowerCase().includes(query);
        }
        return true;
      })
    : [];

  const statuses = data ? [...new Set(data.subquestions.map((sq) => sq.status))] : [];

  const toggleExpanded = (id: string) => {
    setExpandedItems((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const getCoverageColor = (score: number) => {
    if (score >= 0.8) return "text-green-600";
    if (score >= 0.5) return "text-yellow-600";
    return "text-red-600";
  };

  const handleDownload = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `coverage-map-${runId}.json`;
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
        <p>Error loading coverage map: {error}</p>
        <button onClick={() => void fetchData()} className="mt-2 text-sm underline">
          Retry
        </button>
      </div>
    );
  }

  if (!data || data.subquestions.length === 0) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        <BarChart2 className="mx-auto h-8 w-8 mb-2" />
        <p>No coverage map data available for this research run.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header with Overall Coverage */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 p-4 bg-card border border-border rounded-lg">
        <div className="flex items-center gap-4">
          <div className="relative w-20 h-20">
            <svg className="w-full h-full transform -rotate-90">
              <circle
                cx="50"
                cy="50"
                r="45"
                fill="none"
                stroke="currentColor"
                strokeWidth="8"
                className="text-muted-foreground/20"
              />
              <circle
                cx="50"
                cy="50"
                r="45"
                fill="none"
                strokeWidth="8"
                strokeLinecap="round"
                strokeDasharray={`${283 * data.overall_coverage} 283`}
                className={cn(
                  "transition-all duration-500",
                  data.overall_coverage >= 0.8 ? "text-green-500" :
                  data.overall_coverage >= 0.5 ? "text-yellow-500" : "text-red-500"
                )}
              />
            </svg>
            <div className="absolute inset-0 flex items-center justify-center">
              <span className="text-2xl font-bold">{Math.round(data.overall_coverage * 100)}%</span>
            </div>
          </div>
          <div>
            <h3 className="text-lg font-semibold">Overall Coverage</h3>
            <p className="text-sm text-muted-foreground">
              {data.subquestions.length} subquestions • {data.subquestions.filter(s => s.status === "complete").length} complete
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleDownload}
            className="flex items-center gap-2 px-3 py-2 text-sm border border-input bg-background rounded-md hover:bg-accent transition-colors"
          >
            <Download className="h-4 w-4" />
            Export JSON
          </button>
        </div>
      </div>

      {/* Gaps & Unanswered Summary */}
      {(data.evidence_gaps.length > 0 || data.unanswered_questions.length > 0) && (
        <div className="grid gap-4 md:grid-cols-2">
          {data.evidence_gaps.length > 0 && (
            <div className="p-4 bg-yellow-50 border border-yellow-200 rounded-lg">
              <div className="flex items-center gap-2 text-yellow-800 mb-2">
                <AlertCircle className="h-4 w-4" />
                <h4 className="font-medium">Evidence Gaps ({data.evidence_gaps.length})</h4>
              </div>
              <ul className="text-sm text-yellow-700 space-y-1">
                {data.evidence_gaps.slice(0, 5).map((gap, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="flex-shrink-0">•</span>
                    <span>{gap}</span>
                  </li>
                ))}
                {data.evidence_gaps.length > 5 && (
                  <li className="text-xs text-yellow-600">
                    +{data.evidence_gaps.length - 5} more...
                  </li>
                )}
              </ul>
            </div>
          )}
          {data.unanswered_questions.length > 0 && (
            <div className="p-4 bg-red-50 border border-red-200 rounded-lg">
              <div className="flex items-center gap-2 text-red-800 mb-2">
                <AlertCircle className="h-4 w-4" />
                <h4 className="font-medium">Unanswered Questions ({data.unanswered_questions.length})</h4>
              </div>
              <ul className="text-sm text-red-700 space-y-1">
                {data.unanswered_questions.slice(0, 5).map((q, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="flex-shrink-0">•</span>
                    <span>{q}</span>
                  </li>
                ))}
                {data.unanswered_questions.length > 5 && (
                  <li className="text-xs text-red-600">
                    +{data.unanswered_questions.length - 5} more...
                  </li>
                )}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            placeholder="Search subquestions..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-4 py-2 text-sm border border-input bg-background rounded-md focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
        <select
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="px-3 py-2 text-sm border border-input bg-background rounded-md focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <option value="all">All Statuses</option>
          {statuses.map((status) => (
            <option key={status} value={status}>
              {STATUS_CONFIG[status]?.label ?? status}
            </option>
          ))}
        </select>
      </div>

      {/* Subquestions List */}
      <div className="space-y-3">
        {filteredSubquestions.map((sq) => {
          const isExpanded = expandedItems.has(sq.subquestion_id);
          const statusConfig = STATUS_CONFIG[sq.status];
          const supportingPct = sq.sources_collected > 0
            ? Math.round((sq.supporting_evidence_count / sq.sources_collected) * 100)
            : 0;
          const contradictingPct = sq.sources_collected > 0
            ? Math.round((sq.contradicting_evidence_count / sq.sources_collected) * 100)
            : 0;

          return (
            <div
              key={sq.subquestion_id}
              className="border border-border rounded-lg bg-card overflow-hidden"
            >
              {/* Header */}
              <button
                onClick={() => toggleExpanded(sq.subquestion_id)}
                className="w-full p-4 flex items-center gap-3 text-left hover:bg-accent/50 transition-colors"
              >
                <div className={cn("flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center", statusConfig.color)}>
                  {statusConfig.icon}
                </div>
                <div className="flex-1 min-w-0">
                  <p className="font-medium truncate">{sq.question}</p>
                  <div className="flex flex-wrap items-center gap-2 mt-1 text-xs text-muted-foreground">
                    <span className={cn("px-2 py-0.5 rounded-full", statusConfig.color)}>
                      {statusConfig.label}
                    </span>
                    <span className={cn("font-medium", getCoverageColor(sq.coverage_score))}>
                      Coverage: {Math.round(sq.coverage_score * 100)}%
                    </span>
                    <span>Sources: {sq.sources_collected}</span>
                    <span className="text-green-600">Supporting: {sq.supporting_evidence_count}</span>
                    <span className="text-red-600">Contradicting: {sq.contradicting_evidence_count}</span>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {sq.assigned_agents.map((agent) => (
                    <span
                      key={agent}
                      className={cn(
                        "px-2 py-0.5 rounded-full text-xs font-medium",
                        AGENT_COLORS[agent] ?? "bg-gray-100 text-gray-700"
                      )}
                    >
                      {agent.replace("_", " ")}
                    </span>
                  ))}
                  <ChevronDown
                    className={cn("h-4 w-4 text-muted-foreground transition-transform", isExpanded && "rotate-180")}
                  />
                </div>
              </button>

              {/* Expanded Content */}
              {isExpanded && (
                <div className="border-t border-border p-4 space-y-4 bg-muted/30">
                  {/* Coverage Bar */}
                  <div>
                    <div className="flex justify-between text-sm mb-1">
                      <span className="text-muted-foreground">Coverage Progress</span>
                      <span className={cn("font-medium", getCoverageColor(sq.coverage_score))}>
                        {Math.round(sq.coverage_score * 100)}%
                      </span>
                    </div>
                    <div className="h-2 bg-muted rounded-full overflow-hidden">
                      <div
                        className={cn(
                          "h-full rounded-full transition-all duration-500",
                          sq.coverage_score >= 0.8 ? "bg-green-500" :
                          sq.coverage_score >= 0.5 ? "bg-yellow-500" : "bg-red-500"
                        )}
                        style={{ width: `${sq.coverage_score * 100}%` }}
                      />
                    </div>
                  </div>

                  {/* Evidence Breakdown */}
                  <div className="grid gap-4 sm:grid-cols-3">
                    <div className="p-3 bg-background rounded border">
                      <div className="text-xs text-muted-foreground">Sources Collected</div>
                      <div className="text-2xl font-bold">{sq.sources_collected}</div>
                    </div>
                    <div className="p-3 bg-background rounded border">
                      <div className="text-xs text-muted-foreground">Supporting Evidence</div>
                      <div className="text-2xl font-bold text-green-600">
                        {sq.supporting_evidence_count} ({supportingPct}%)
                      </div>
                    </div>
                    <div className="p-3 bg-background rounded border">
                      <div className="text-xs text-muted-foreground">Contradicting Evidence</div>
                      <div className="text-2xl font-bold text-red-600">
                        {sq.contradicting_evidence_count} ({contradictingPct}%)
                      </div>
                    </div>
                  </div>

                  {/* Unanswered Aspects */}
                  {sq.unanswered_aspects.length > 0 && (
                    <div>
                      <h5 className="font-medium text-sm mb-2 flex items-center gap-2 text-yellow-700">
                        <AlertCircle className="h-4 w-4" />
                        Unanswered Aspects
                      </h5>
                      <ul className="space-y-1 text-sm">
                        {sq.unanswered_aspects.map((aspect, i) => (
                          <li key={i} className="flex items-start gap-2 text-yellow-800 bg-yellow-50 p-2 rounded">
                            <span className="flex-shrink-0">•</span>
                            <span>{aspect}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Limitations */}
                  {sq.limitations.length > 0 && (
                    <div>
                      <h5 className="font-medium text-sm mb-2 flex items-center gap-2 text-gray-700">
                        <Info className="h-4 w-4" />
                        Limitations
                      </h5>
                      <ul className="space-y-1 text-sm text-gray-600">
                        {sq.limitations.map((lim, i) => (
                          <li key={i} className="flex items-start gap-2">
                            <span className="flex-shrink-0">•</span>
                            <span>{lim}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {filteredSubquestions.length === 0 && data && (
        <div className="text-center py-8 text-muted-foreground">
          <Filter className="mx-auto h-8 w-8 mb-2" />
          <p>No subquestions match the current filters.</p>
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