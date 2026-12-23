"use client";

import { watchRun, isFinalRun } from "@/lib/watch-run";
import { api } from "@/lib/api";
import React, { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Loader2, ArrowLeft, Download, AlertCircle, CheckCircle, Clock, Brain, Search, FileText, BarChart2, GitBranch, Zap, Users, Calendar, Type, Ruler, Lightbulb, HelpCircle, Info, ChevronDown, ChevronUp } from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { cn } from "@/lib/utils";
import { EvidenceGraphVisualization } from "@/components/evidence-graph-visualization";
import { CoverageMapVisualization } from "@/components/coverage-map-visualization";
import { ContradictionEngineVisualization } from "@/components/contradiction-engine-visualization";
import { ReproducibilityManifestViewer } from "@/components/reproducibility-manifest-viewer";

interface ResearchRun {
  id: string;
  question: string;
  mode: string;
  status: string;
  progress: number;
  current_stage: string;
  config: Record<string, unknown>;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  report: Record<string, unknown> | null;
  evaluation: Record<string, unknown> | null;
  error: string | null;
}

function Report({ data }: { data: Record<string, unknown> }) {
  const sections = [
    ["executive_summary", "Executive summary"], ["research_scope", "Scope"],
    ["methodology", "Methodology"], ["key_findings", "Key findings"],
    ["evidence_analysis", "Evidence analysis"], ["contradictory_findings", "Contradictions"],
    ["limitations", "Limitations"], ["conclusion", "Conclusion"],
  ];
  const references: unknown[] = Array.isArray(data.references) ? data.references : [];
  return (
    <article className="space-y-6 break-words text-foreground">
      {typeof data.title === "string" && <h2>{data.title}</h2>}
      {sections.map(([key, title]) => {
        const value = data[key];
        if (!value) return null;
        return (
          <section key={key}>
            <h3>{title}</h3>
            {Array.isArray(value) ? <ul>{value.map((item, index) => (
              <li key={index}>{String(item)}</li>
            ))}</ul> : <p className="whitespace-pre-wrap">{String(value)}</p>}
          </section>
        );
      })}
      <h3>References</h3>
      {references.length === 0 && <p>No references were returned for this report.</p>}
      <ol>
        {references.map((item, index) => {
          if (!item || typeof item !== "object") return <li key={index}>{String(item)}</li>;
          const ref = item as Record<string, unknown>;
          const title = String(ref.title || ref.url || ref.doi || "Untitled source");
          const url = typeof ref.url === "string" ? ref.url : "";
          return (
            <li key={index}>
              {/^https?:\/\//i.test(url) ? (
                <a href={url} target="_blank" rel="noopener noreferrer" className="underline">{title}</a>
              ) : title}
              {typeof ref.publisher === "string" && ref.publisher && <span> · {ref.publisher}</span>}
            </li>
          );
        })}
      </ol>
    </article>
  );
}

export default function ResearchDetailPage() {
  const params = useParams();
  const runId = params.id as string;
  return <ResearchDetail key={runId} runId={runId} />;
}

function ResearchDetail({ runId }: { runId: string }) {
  const router = useRouter();

  const [run, setRun] = useState<ResearchRun | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState("report");
  const [attempt, setAttempt] = useState(0);
  const retry = () => {
    setLoading(true);
    setAttempt(value => value + 1);
  };

  useEffect(() => {
    return watchRun<ResearchRun>(
      signal => api.getResearch(runId, signal),
      (snapshot, message) => {
        setRun(snapshot);
        setError(message);
        setLoading(false);
      },
    );
  }, [runId, attempt]);

  const formatDate = (dateString: string | null) => {
    if (!dateString) return "—";
    try {
      return new Date(dateString).toLocaleString();
    } catch {
      return dateString;
    }
  };

  const getStatusConfig = (status: string) => {
    switch (status) {
      case "completed":
        return { label: "Completed", color: "bg-green-100 text-green-700", icon: <CheckCircle className="h-3 w-3" /> };
      case "failed":
        return { label: "Failed", color: "bg-red-100 text-red-700", icon: <AlertCircle className="h-3 w-3" /> };
      case "running":
        return { label: "Running", color: "bg-blue-100 text-blue-700", icon: <Loader2 className="h-3 w-3 animate-spin" /> };
      case "created":
        return { label: "Created", color: "bg-gray-100 text-gray-700", icon: <Clock className="h-3 w-3" /> };
      default:
        return { label: status, color: "bg-gray-100 text-gray-700", icon: <Clock className="h-3 w-3" /> };
    }
  };

  const getModeConfig = (mode: string) => {
    switch (mode) {
      case "quick":
        return { label: "Quick", color: "bg-green-100 text-green-700" };
      case "standard":
        return { label: "Standard", color: "bg-blue-100 text-blue-700" };
      case "deep":
        return { label: "Deep", color: "bg-purple-100 text-purple-700" };
      default:
        return { label: mode, color: "bg-gray-100 text-gray-700" };
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  if (error && !run) {
    return (
      <div className="text-center py-12">
        <AlertCircle className="mx-auto h-12 w-12 text-destructive mb-4" />
        <h2 className="text-xl font-semibold mb-2">Error</h2>
        <p className="text-muted-foreground mb-4" role="status">{error}</p>
        <Button className="mr-2" onClick={retry}>Retry now</Button>
        <Button onClick={() => router.back()} variant="outline">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Go Back
        </Button>
      </div>
    );
  }

  if (!run) {
    return (
      <div className="text-center py-12">
        <Search className="mx-auto h-12 w-12 text-muted-foreground mb-4" />
        <h2 className="text-xl font-semibold mb-2">Research Not Found</h2>
        <Button onClick={() => router.back()} variant="outline">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Go Back
        </Button>
      </div>
    );
  }

  const statusConfig = getStatusConfig(run.status);
  const modeConfig = getModeConfig(run.mode);

  return (
    <div className="container mx-auto py-8 px-4 space-y-6">
      {error && (
        <div role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4">
          <span>{error}</span>
          <Button variant="outline" onClick={retry}>Retry now</Button>
        </div>
      )}
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
        <div className="flex items-start gap-4 min-w-0">
          <Button variant="ghost" size="icon" onClick={() => router.back()}>
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div className="min-w-0">
            <h1 className="text-2xl font-bold break-words max-w-2xl">{run.question}</h1>
            <div className="flex flex-wrap items-center gap-2 mt-2">
              <Badge className={cn("gap-1", statusConfig.color)}>{statusConfig.icon}<span>{statusConfig.label}</span></Badge>
              <Badge className={cn("gap-1", modeConfig.color)}><Brain className="h-3 w-3" /><span>{modeConfig.label}</span></Badge>
              <span className="text-sm text-muted-foreground">
                Created {formatDistanceToNow(new Date(run.created_at), { addSuffix: true })}
              </span>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={() => router.back()}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to List
          </Button>
        </div>
      </div>

      {/* Progress Bar */}
      <Card>
        <CardContent className="pt-4">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-2">
              <span className="text-sm font-medium">Progress</span>
              <span className="text-sm text-muted-foreground">{run.current_stage}</span>
            </div>
            <span className="text-sm font-mono text-muted-foreground">{Math.round(run.progress * 100)}%</span>
          </div>
          <div className="h-2 bg-muted rounded-full overflow-hidden">
            <div
              className={cn(
                "h-full rounded-full transition-all duration-300",
                run.status === "completed" ? "bg-green-500" :
                run.status === "failed" ? "bg-red-500" : "bg-primary"
              )}
              style={{ width: `${run.progress * 100}%` }}
            />
          </div>
        </CardContent>
      </Card>

      {/* Error Display */}
      {run.error && (
        <Card className="border-destructive/50 bg-destructive/5">
          <CardContent className="pt-4">
            <div className="flex items-start gap-3 text-destructive">
              <AlertCircle className="h-5 w-5 flex-shrink-0" />
              <div>
                <h4 className="font-medium">Research Failed</h4>
                <p className="text-sm mt-1">{run.error}</p>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Tabs */}
      <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
        <TabsList className="grid w-full grid-cols-7">
          <TabsTrigger value="report">Report</TabsTrigger>
          <TabsTrigger value="evidence-graph">Evidence Graph</TabsTrigger>
          <TabsTrigger value="coverage-map">Coverage Map</TabsTrigger>
          <TabsTrigger value="contradictions">Contradictions</TabsTrigger>
          <TabsTrigger value="reproducibility">Reproducibility</TabsTrigger>
          <TabsTrigger value="evaluation">Evaluation</TabsTrigger>
          <TabsTrigger value="details">Details</TabsTrigger>
        </TabsList>

        {/* Report Tab */}
        <TabsContent value="report" className="space-y-4">
          {run.report ? (
            <div className="prose prose-lg max-w-none">
              {typeof run.report === "string" ? (
                <div className="whitespace-pre-wrap">{run.report}</div>
              ) : (
                <Report data={run.report} />
              )}
            </div>
          ) : isFinalRun(run.status) ? (
            <div className="text-center py-12 text-muted-foreground">
              <FileText className="mx-auto h-12 w-12 mb-4" />
              <p>This run ended without a report.</p>
            </div>
          ) : (
            <div className="text-center py-12 text-muted-foreground">
              <Loader2 className="mx-auto h-12 w-12 animate-spin mb-4" />
              <p>Generating report... ({Math.round(run.progress * 100)}%)</p>
            </div>
          )}
        </TabsContent>

        {/* Evidence Graph Tab */}
        <TabsContent value="evidence-graph">
          <EvidenceGraphVisualization runId={runId} />
        </TabsContent>

        {/* Coverage Map Tab */}
        <TabsContent value="coverage-map">
          <CoverageMapVisualization runId={runId} />
        </TabsContent>

        {/* Contradictions Tab */}
        <TabsContent value="contradictions">
          <ContradictionEngineVisualization runId={runId} />
        </TabsContent>

        {/* Reproducibility Tab */}
        <TabsContent value="reproducibility">
          <ReproducibilityManifestViewer runId={runId} />
        </TabsContent>

        {/* Evaluation Tab */}
        <TabsContent value="evaluation" className="space-y-4">
          {run.evaluation ? (
            <div className="prose prose-lg max-w-none">
              {typeof run.evaluation === "string" ? (
                <div className="whitespace-pre-wrap">{run.evaluation}</div>
              ) : (
                <pre className="bg-muted p-4 rounded overflow-auto text-sm">
                  {JSON.stringify(run.evaluation, null, 2)}
                </pre>
              )}
            </div>
          ) : (
            <div className="text-center py-12 text-muted-foreground">
              <BarChart2 className="mx-auto h-12 w-12 mb-4" />
              <p>Evaluation not yet available</p>
            </div>
          )}
        </TabsContent>

        {/* Details Tab */}
        <TabsContent value="details" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Run Information</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                <div>
                  <dt className="text-muted-foreground">Run ID</dt>
                  <dd className="font-mono text-xs break-all">{run.id}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Status</dt>
                  <dd>
                    <Badge className={cn("mt-1", statusConfig.color)}>
                      {statusConfig.icon}
                      <span>{statusConfig.label}</span>
                    </Badge>
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Mode</dt>
                  <dd>
                    <Badge className={cn("mt-1", modeConfig.color)}>
                      <Brain className="h-3 w-3" />
                      <span>{modeConfig.label}</span>
                    </Badge>
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Current Stage</dt>
                  <dd className="font-medium">{run.current_stage}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Progress</dt>
                  <dd className="font-mono">{Math.round(run.progress * 100)}%</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Created</dt>
                  <dd>{formatDate(run.created_at)}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Started</dt>
                  <dd>{formatDate(run.started_at)}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Completed</dt>
                  <dd>{formatDate(run.completed_at)}</dd>
                </div>
              </dl>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Configuration</CardTitle>
            </CardHeader>
            <CardContent>
              <pre className="bg-muted p-4 rounded overflow-auto text-sm max-h-64">
                {JSON.stringify(run.config, null, 2)}
              </pre>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}