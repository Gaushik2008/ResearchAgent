"use client";

import { api } from "@/lib/api";
import React, { useCallback, useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Download, Copy, Check, ExternalLink, FileText, Database, Cpu, Clock, AlertCircle, Info, Search } from "lucide-react";
import { cn } from "@/lib/utils";

interface ReproducibilityManifest {
  run_id: string;
  question: string;
  mode: string;
  plan: Record<string, unknown> | null;
  search_queries: string[];
  model_identifier: string;
  prompt_versions: Record<string, string>;
  source_ids: string[];
  evidence_ids: string[];
  claim_ids: string[];
  evaluation_criteria: Record<string, unknown>;
  budget_config: Record<string, unknown>;
  actual_resource_usage: Record<string, unknown>;
  report_version: number;
  known_limitations: string[];
  generated_at: string;
}

interface ReproducibilityManifestViewerProps {
  runId: string;
  initialData?: ReproducibilityManifest;
}

export function ReproducibilityManifestViewer({ runId, initialData }: ReproducibilityManifestViewerProps) {
  const [data, setData] = useState<ReproducibilityManifest | null>(initialData ?? null);
  const [loading, setLoading] = useState(!initialData);
  const [error, setError] = useState<string | null>(null);
  const [expandedSections, setExpandedSections] = useState<Set<string>>(new Set([
    "overview",
    "plan",
    "model",
    "sources",
    "budget",
    "limitations",
  ]));

  const fetchData = useCallback(async (signal?: AbortSignal) => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.getReproducibilityManifest(runId);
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

  const toggleSection = (section: string) => {
    setExpandedSections((prev) => {
      const next = new Set(prev);
      if (next.has(section)) next.delete(section);
      else next.add(section);
      return next;
    });
  };

  const handleDownload = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `reproducibility-manifest-${runId}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
  };

  const formatDate = (dateString: string) => {
    try {
      return new Date(dateString).toLocaleString();
    } catch {
      return dateString;
    }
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
        <p>Error loading reproducibility manifest: {error}</p>
        <button onClick={() => void fetchData()} className="mt-2 text-sm underline">
          Retry
        </button>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        <FileText className="mx-auto h-8 w-8 mb-2" />
        <p>No reproducibility manifest available for this research run.</p>
      </div>
    );
  }

  const sections = [
    {
      id: "overview",
      title: "Overview",
      icon: FileText,
      render: () => (
        <dl className="space-y-3 text-sm">
          <div className="grid grid-cols-2 gap-2">
            <dt className="text-muted-foreground">Run ID</dt>
            <dd className="font-mono text-xs break-all">{data.run_id}</dd>
            <dt className="text-muted-foreground">Question</dt>
            <dd className="col-span-2">{data.question}</dd>
            <dt className="text-muted-foreground">Mode</dt>
            <dd><span className="px-2 py-0.5 rounded-full text-xs bg-primary/10 text-primary">{data.mode}</span></dd>
            <dt className="text-muted-foreground">Report Version</dt>
            <dd>{data.report_version}</dd>
            <dt className="text-muted-foreground">Generated At</dt>
            <dd>{formatDate(data.generated_at)}</dd>
          </div>
        </dl>
      ),
    },
    {
      id: "model",
      title: "Model Configuration",
      icon: Cpu,
      render: () => (
        <dl className="space-y-3 text-sm">
          <div className="grid grid-cols-2 gap-2">
            <dt className="text-muted-foreground">Model Identifier</dt>
            <dd className="font-mono text-xs break-all">{data.model_identifier}</dd>
            <dt className="text-muted-foreground">Prompt Versions</dt>
            <dd className="col-span-2">
              <pre className="bg-muted p-3 rounded text-xs overflow-auto max-h-40">
                {JSON.stringify(data.prompt_versions, null, 2)}
              </pre>
            </dd>
          </div>
        </dl>
      ),
    },
    {
      id: "plan",
      title: "Research Plan",
      icon: Database,
      render: () => (
        <div>
          {data.plan ? (
            <pre className="bg-muted p-3 rounded text-xs overflow-auto max-h-64">
              {JSON.stringify(data.plan, null, 2)}
            </pre>
          ) : (
            <p className="text-muted-foreground text-sm">No plan recorded</p>
          )}
        </div>
      ),
    },
    {
      id: "queries",
      title: "Search Queries",
      icon: Search,
      render: () => (
        <div>
          {data.search_queries.length > 0 ? (
            <ol className="space-y-2 text-sm">
              {data.search_queries.map((query, i) => (
                <li key={i} className="flex items-start gap-2 p-2 bg-muted rounded">
                  <span className="text-xs text-muted-foreground font-mono">{i + 1}.</span>
                  <code className="flex-1 break-all">{query}</code>
                  <button
                    onClick={() => copyToClipboard(query)}
                    className="text-muted-foreground hover:text-foreground text-xs p-1"
                    title="Copy"
                  >
                    <Copy className="h-3 w-3" />
                  </button>
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-muted-foreground text-sm">No search queries recorded</p>
          )}
        </div>
      ),
    },
    {
      id: "sources",
      title: "Sources & Evidence",
      icon: Database,
      render: () => (
        <dl className="space-y-3 text-sm">
          <div className="grid grid-cols-2 gap-2">
            <dt className="text-muted-foreground">Source IDs ({data.source_ids.length})</dt>
            <dd className="col-span-2">
              <div className="space-y-1 max-h-40 overflow-auto">
                {data.source_ids.map((id, i) => (
                  <div key={i} className="flex items-center gap-2 text-xs font-mono bg-background p-1.5 rounded border">
                    <code>{id}</code>
                    <button
                      onClick={() => copyToClipboard(id)}
                      className="text-muted-foreground hover:text-foreground p-0.5"
                      title="Copy"
                    >
                      <Copy className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            </dd>
            <dt className="text-muted-foreground">Evidence IDs ({data.evidence_ids.length})</dt>
            <dd className="col-span-2">
              <div className="space-y-1 max-h-40 overflow-auto">
                {data.evidence_ids.map((id, i) => (
                  <div key={i} className="flex items-center gap-2 text-xs font-mono bg-background p-1.5 rounded border">
                    <code>{id}</code>
                    <button
                      onClick={() => copyToClipboard(id)}
                      className="text-muted-foreground hover:text-foreground p-0.5"
                      title="Copy"
                    >
                      <Copy className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            </dd>
            <dt className="text-muted-foreground">Claim IDs ({data.claim_ids.length})</dt>
            <dd className="col-span-2">
              <div className="space-y-1 max-h-40 overflow-auto">
                {data.claim_ids.map((id, i) => (
                  <div key={i} className="flex items-center gap-2 text-xs font-mono bg-background p-1.5 rounded border">
                    <code>{id}</code>
                    <button
                      onClick={() => copyToClipboard(id)}
                      className="text-muted-foreground hover:text-foreground p-0.5"
                      title="Copy"
                    >
                      <Copy className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            </dd>
          </div>
        </dl>
      ),
    },
    {
      id: "evaluation",
      title: "Evaluation Criteria",
      icon: Check,
      render: () => (
        <pre className="bg-muted p-3 rounded text-xs overflow-auto max-h-64">
          {JSON.stringify(data.evaluation_criteria, null, 2)}
        </pre>
      ),
    },
    {
      id: "budget",
      title: "Budget & Resource Usage",
      icon: Cpu,
      render: () => (
        <div className="space-y-4">
          <div>
            <h5 className="font-medium text-sm mb-2">Budget Configuration</h5>
            <pre className="bg-muted p-3 rounded text-xs overflow-auto max-h-40">
              {JSON.stringify(data.budget_config, null, 2)}
            </pre>
          </div>
          <div>
            <h5 className="font-medium text-sm mb-2">Actual Resource Usage</h5>
            <pre className="bg-muted p-3 rounded text-xs overflow-auto max-h-40">
              {JSON.stringify(data.actual_resource_usage, null, 2)}
            </pre>
          </div>
        </div>
      ),
    },
    {
      id: "limitations",
      title: "Known Limitations",
      icon: AlertCircle,
      render: () => (
        <div>
          {data.known_limitations.length > 0 ? (
            <ul className="space-y-2 text-sm">
              {data.known_limitations.map((lim, i) => (
                <li key={i} className="flex items-start gap-2 p-3 bg-yellow-50 border border-yellow-200 rounded">
                  <AlertCircle className="h-4 w-4 text-yellow-600 flex-shrink-0 mt-0.5" />
                  <span className="text-yellow-800">{lim}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground text-sm">No known limitations recorded</p>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 p-4 bg-card border border-border rounded-lg">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-primary/10 rounded-lg">
            <FileText className="h-6 w-6 text-primary" />
          </div>
          <div>
            <h3 className="font-semibold">Reproducibility Manifest</h3>
            <p className="text-sm text-muted-foreground">
              Complete execution trace for research run {data.run_id.slice(0, 8)}...
            </p>
          </div>
        </div>
        <button
          onClick={handleDownload}
          className="flex items-center gap-2 px-3 py-2 text-sm border border-input bg-background rounded-md hover:bg-accent transition-colors"
        >
          <Download className="h-4 w-4" />
          Download JSON
        </button>
      </div>

      {/* Sections */}
      <div className="space-y-3">
        {sections.map((section) => {
          const isExpanded = expandedSections.has(section.id);
          const Icon = section.icon;

          return (
            <div key={section.id} className="border border-border rounded-lg bg-card overflow-hidden">
              <button
                onClick={() => toggleSection(section.id)}
                className="w-full p-4 flex items-center gap-3 text-left hover:bg-accent/50 transition-colors"
              >
                <Icon className={cn("h-5 w-5 text-muted-foreground", section.id === "limitations" && "text-yellow-600")} />
                <h4 className="font-medium flex-1">{section.title}</h4>
                <ChevronDown
                  className={cn("h-4 w-4 text-muted-foreground transition-transform", isExpanded && "rotate-180")}
                />
              </button>
              {isExpanded && (
                <div className="border-t border-border p-4 bg-muted/30">
                  {section.render()}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Verification Note */}
      <div className="p-4 bg-blue-50 border border-blue-200 rounded-lg">
        <div className="flex items-start gap-3">
          <Info className="h-5 w-5 text-blue-600 flex-shrink-0 mt-0.5" />
          <div className="text-sm text-blue-800">
            <p className="font-medium mb-1">How to Use This Manifest</p>
            <ul className="space-y-1 list-disc list-inside">
              <li>Re-run with identical <code className="bg-blue-100 px-1 rounded">model_identifier</code> and <code className="bg-blue-100 px-1 rounded">prompt_versions</code></li>
              <li>Use <code className="bg-blue-100 px-1 rounded">search_queries</code> to reproduce source retrieval</li>
              <li>Verify <code className="bg-blue-100 px-1 rounded">source_ids</code>, <code className="bg-blue-100 px-1 rounded">evidence_ids</code>, <code className="bg-blue-100 px-1 rounded">claim_ids</code> match</li>
              <li>Compare <code className="bg-blue-100 px-1 rounded">actual_resource_usage</code> against <code className="bg-blue-100 px-1 rounded">budget_config</code></li>
              <li>Report discrepancies as reproducibility issues</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}