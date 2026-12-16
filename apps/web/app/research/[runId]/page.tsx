'use client';

import { useEffect, useState, useCallback, useRef } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { formatDateTime, formatDuration } from '@/lib/utils';
import { api } from '@/lib/api';
import type { ResearchRun, ResearchStatus, SSEEvent, BudgetStatus, TaskRecord, AgentStatus, SourceRecord, EvidenceRecord, ClaimRecord, ContradictionRecord } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Separator } from '@/components/ui/separator';
import { Label } from '@/components/ui/label';
import {
  Brain,
  Search,
  CheckCircle,
  XCircle,
  AlertCircle,
  PauseCircle,
  Clock,
  Shield,
  Loader2,
  FileText,
  Link2,
  ChevronLeft,
  ChevronRight,
  Play,
  Square,
  RotateCcw,
  Download,
  Eye,
  Zap,
  GitBranch,
  Network,
  Filter,
  X,
  RefreshCw,
} from 'lucide-react';
import { useAuth } from '@/lib/auth';
import { toast } from '@/hooks/use-toast';
import { EvidenceInspector } from '@/components/evidence-inspector';
import { AgentVisualization } from '@/components/agent-visualization';

const statusConfig: Record<ResearchStatus, { label: string; icon: React.ReactNode; color: string; bgColor: string }> = {
  created: { label: 'Created', icon: <Clock className="h-3 w-3" />, color: 'text-gray-500', bgColor: 'bg-gray-100 dark:bg-gray-800' },
  queued: { label: 'Queued', icon: <Clock className="h-3 w-3" />, color: 'text-gray-500', bgColor: 'bg-gray-100 dark:bg-gray-800' },
  planning: { label: 'Planning', icon: <Brain className="h-3 w-3" />, color: 'text-blue-500', bgColor: 'bg-blue-100 dark:bg-blue-900/30' },
  researching: { label: 'Researching', icon: <Search className="h-3 w-3" />, color: 'text-yellow-500', bgColor: 'bg-yellow-100 dark:bg-yellow-900/30' },
  verifying: { label: 'Verifying', icon: <Shield className="h-3 w-3" />, color: 'text-orange-500', bgColor: 'bg-orange-100 dark:bg-orange-900/30' },
  synthesizing: { label: 'Synthesizing', icon: <Brain className="h-3 w-3" />, color: 'text-purple-500', bgColor: 'bg-purple-100 dark:bg-purple-900/30' },
  writing: { label: 'Writing', icon: <FileText className="h-3 w-3" />, color: 'text-indigo-500', bgColor: 'bg-indigo-100 dark:bg-indigo-900/30' },
  evaluating: { label: 'Evaluating', icon: <CheckCircle className="h-3 w-3" />, color: 'text-teal-500', bgColor: 'bg-teal-100 dark:bg-teal-900/30' },
  revising: { label: 'Revising', icon: <AlertCircle className="h-3 w-3" />, color: 'text-pink-500', bgColor: 'bg-pink-100 dark:bg-pink-900/30' },
  completed: { label: 'Completed', icon: <CheckCircle className="h-3 w-3" />, color: 'text-green-500', bgColor: 'bg-green-100 dark:bg-green-900/30' },
  failed: { label: 'Failed', icon: <XCircle className="h-3 w-3" />, color: 'text-red-500', bgColor: 'bg-red-100 dark:bg-red-900/30' },
  partial: { label: 'Partial', icon: <AlertCircle className="h-3 w-3" />, color: 'text-amber-500', bgColor: 'bg-amber-100 dark:bg-amber-900/30' },
  cancelled: { label: 'Cancelled', icon: <PauseCircle className="h-3 w-3" />, color: 'text-gray-500', bgColor: 'bg-gray-100 dark:bg-gray-800' },
  interrupted: { label: 'Interrupted', icon: <PauseCircle className="h-3 w-3" />, color: 'text-gray-500', bgColor: 'bg-gray-100 dark:bg-gray-800' },
  budget_exhausted: { label: 'Budget Exhausted', icon: <AlertCircle className="h-3 w-3" />, color: 'text-red-500', bgColor: 'bg-red-100 dark:bg-red-900/30' },
};

const agentTypeLabels: Record<string, string> = {
  planner: 'Planner',
  web_researcher: 'Web Researcher',
  academic_researcher: 'Academic Researcher',
  data_researcher: 'Data Researcher',
  source_verifier: 'Source Verifier',
  evidence_analyst: 'Evidence Analyst',
  report_writer: 'Report Writer',
  critic: 'Critic',
  supervisor: 'Supervisor',
};

const agentTypeIcons: Record<string, React.ReactNode> = {
  planner: <Brain className="h-4 w-4" />,
  web_researcher: <Search className="h-4 w-4" />,
  academic_researcher: <FileText className="h-4 w-4" />,
  data_researcher: <Zap className="h-4 w-4" />,
  source_verifier: <Shield className="h-4 w-4" />,
  evidence_analyst: <Network className="h-4 w-4" />,
  report_writer: <FileText className="h-4 w-4" />,
  critic: <AlertCircle className="h-4 w-4" />,
  supervisor: <GitBranch className="h-4 w-4" />,
};

const taskStatusConfig = {
  pending: { label: 'Pending', color: 'text-gray-500', bgColor: 'bg-gray-100 dark:bg-gray-800', icon: <Clock className="h-3 w-3" /> },
  in_progress: { label: 'In Progress', color: 'text-blue-500', bgColor: 'bg-blue-100 dark:bg-blue-900/30', icon: <Loader2 className="h-3 w-3 animate-spin" /> },
  completed: { label: 'Completed', color: 'text-green-500', bgColor: 'bg-green-100 dark:bg-green-900/30', icon: <CheckCircle className="h-3 w-3" /> },
  failed: { label: 'Failed', color: 'text-red-500', bgColor: 'bg-red-100 dark:bg-red-900/30', icon: <XCircle className="h-3 w-3" /> },
};

const agentStatusConfig = {
  idle: { label: 'Idle', color: 'text-gray-500', bgColor: 'bg-gray-100 dark:bg-gray-800' },
  running: { label: 'Running', color: 'text-blue-500', bgColor: 'bg-blue-100 dark:bg-blue-900/30' },
  completed: { label: 'Completed', color: 'text-green-500', bgColor: 'bg-green-100 dark:bg-green-900/30' },
  failed: { label: 'Failed', color: 'text-red-500', bgColor: 'bg-red-100 dark:bg-red-900/30' },
};

const terminalStatuses: ResearchStatus[] = ['completed', 'failed', 'partial', 'cancelled', 'interrupted', 'budget_exhausted'];

export default function ResearchDetailPage() {
  const params = useParams();
  const router = useRouter();
  const { user } = useAuth();
  const runId = params.runId as string;

  const [run, setRun] = useState<ResearchRun | null>(null);
  const [budget, setBudget] = useState<BudgetStatus | null>(null);
  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [agents, setAgents] = useState<AgentStatus[]>([]);
  const [sources, setSources] = useState<SourceRecord[]>([]);
  const [evidence, setEvidence] = useState<EvidenceRecord[]>([]);
  const [claims, setClaims] = useState<ClaimRecord[]>([]);
  const [contradictions, setContradictions] = useState<ContradictionRecord[]>([]);
  const [events, setEvents] = useState<SSEEvent[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isConnected, setIsConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'overview' | 'agents' | 'tasks' | 'sources' | 'evidence' | 'claims' | 'contradictions' | 'events'>('overview');
  const eventSourceRef = useRef<EventSource | null>(null);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const reconnectAttempts = useRef(0);
  const maxReconnectAttempts = 5;

  const fetchRun = useCallback(async () => {
    try {
      const data = await api.getResearch(runId);
      setRun(data);
      if (data.budget) setBudget(data.budget);
      if (data.tasks) setTasks(data.tasks);
      if (data.agents) setAgents(data.agents);
      if (data.sources) setSources(data.sources);
      if (data.evidence) setEvidence(data.evidence);
      if (data.claims) setClaims(data.claims);
      if (data.contradictions) setContradictions(data.contradictions);
    } catch (err) {
      console.error('Failed to fetch research:', err);
      setError('Failed to load research run');
    } finally {
      setIsLoading(false);
    }
  }, [runId]);

  const connectSSE = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }

    const eventSource = api.createEventSource(runId);
    eventSourceRef.current = eventSource;

    eventSource.onopen = () => {
      setIsConnected(true);
      reconnectAttempts.current = 0;
    };

    eventSource.onmessage = (event) => {
      try {
        const data: SSEEvent = JSON.parse(event.data);
        setEvents((prev) => [...prev, data].slice(-100));

        // Update run with latest status
        setRun((prev) => prev ? {
          ...prev,
          status: data.status,
          progress: data.progress,
          current_stage: data.stage,
          updated_at: data.updated_at || new Date().toISOString(),
        } : null);

        // If terminal state, close connection
        if (terminalStatuses.includes(data.status)) {
          eventSource.close();
          setIsConnected(false);
          fetchRun(); // Refresh full data
        }
      } catch (err) {
        console.error('Failed to parse SSE event:', err);
      }
    };

    eventSource.onerror = () => {
      setIsConnected(false);
      eventSource.close();

      if (reconnectAttempts.current < maxReconnectAttempts) {
        reconnectAttempts.current++;
        const delay = Math.min(1000 * Math.pow(2, reconnectAttempts.current), 30000);
        reconnectTimeoutRef.current = setTimeout(() => {
          connectSSE();
        }, delay);
      } else {
        toast({
          title: 'Connection Lost',
          description: 'Unable to reconnect to research stream. Please refresh the page.',
          variant: 'destructive',
        });
      }
    };
  }, [runId, fetchRun]);

  const disconnectSSE = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
    }
    setIsConnected(false);
  }, []);

  useEffect(() => {
    fetchRun();
    connectSSE();

    return () => {
      disconnectSSE();
    };
  }, [fetchRun, connectSSE, disconnectSSE]);

  const handleCancel = async () => {
    if (!confirm('Are you sure you want to cancel this research run?')) return;
    try {
      await api.client.post(`/research/${runId}/cancel`);
      toast({ title: 'Cancelled', description: 'Research run has been cancelled' });
      fetchRun();
    } catch (err) {
      toast({ title: 'Error', description: 'Failed to cancel research run', variant: 'destructive' });
    }
  };

  const handleResume = async () => {
    try {
      await api.client.post(`/research/${runId}/resume`);
      toast({ title: 'Resumed', description: 'Research run has been resumed' });
      fetchRun();
    } catch (err) {
      toast({ title: 'Error', description: 'Failed to resume research run', variant: 'destructive' });
    }
  };

  const handleRetry = async () => {
    try {
      await api.client.post(`/research/${runId}/retry`);
      toast({ title: 'Retrying', description: 'Research run has been queued for retry' });
      fetchRun();
    } catch (err) {
      toast({ title: 'Error', description: 'Failed to retry research run', variant: 'destructive' });
    }
  };

  const handleExportManifest = async () => {
    try {
      const response = await api.client.get(`/research/${runId}/manifest`, { responseType: 'blob' });
      const blob = new Blob([response.data], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `research-manifest-${runId}.json`;
      a.click();
      URL.revokeObjectURL(url);
      toast({ title: 'Exported', description: 'Research manifest downloaded' });
    } catch (err) {
      toast({ title: 'Error', description: 'Failed to export manifest', variant: 'destructive' });
    }
  };

  if (isLoading) {
    return (
      <div className="container mx-auto py-8 px-4">
        <div className="flex items-center justify-center h-[60vh]">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      </div>
    );
  }

  if (error || !run) {
    return (
      <div className="container mx-auto py-8 px-4">
        <Card className="max-w-2xl mx-auto">
          <CardContent className="py-12 text-center">
            <AlertCircle className="mx-auto h-12 w-12 text-red-500 mb-4" />
            <h3 className="text-lg font-medium mb-2">Unable to load research</h3>
            <p className="text-muted-foreground mb-4">{error || 'Research run not found'}</p>
            <Button onClick={() => router.push('/research')}>Back to Dashboard</Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  const status = statusConfig[run.status] || { label: run.status, icon: null, color: 'text-gray-500', bgColor: 'bg-gray-100 dark:bg-gray-800' };
  const isTerminal = terminalStatuses.includes(run.status);
  const canCancel = !isTerminal && run.status !== 'failed';
  const canResume = run.status === 'interrupted' || run.status === 'cancelled';
  const canRetry = run.status === 'failed';

  return (
    <div className="container mx-auto py-6 px-4">
      {/* Header */}
      <div className="mb-6">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4 mb-6">
          <div className="flex-1">
            <h1 className="text-2xl font-bold tracking-tight">{run.question}</h1>
            <div className="flex flex-wrap items-center gap-3 mt-2">
              <Badge variant="secondary" className={status.bgColor}>
                {status.icon}
                <span className={status.color}>{status.label}</span>
              </Badge>
              <Badge variant="outline">
                <span className="capitalize">{run.mode}</span>
              </Badge>
              <Badge variant="outline" className={isConnected ? 'bg-green-50 dark:bg-green-900/20 text-green-700 dark:text-green-400' : 'bg-yellow-50 dark:bg-yellow-900/20 text-yellow-700 dark:text-yellow-400'}>
                {isConnected ? (
                  <>
                    <Loader2 className="mr-1 h-3 w-3 animate-spin" />
                    Live
                  </>
                ) : (
                  <>
                    <PauseCircle className="mr-1 h-3 w-3" />
                    Disconnected
                  </>
                )}
              </Badge>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {canCancel && (
              <Button variant="destructive" onClick={handleCancel} size="sm">
                <Square className="mr-2 h-4 w-4" />
                Cancel
              </Button>
            )}
            {canResume && (
              <Button variant="default" onClick={handleResume} size="sm">
                <Play className="mr-2 h-4 w-4" />
                Resume
              </Button>
            )}
            {canRetry && (
              <Button variant="default" onClick={handleRetry} size="sm">
                <RotateCcw className="mr-2 h-4 w-4" />
                Retry
              </Button>
            )}
            {run.status === 'completed' && run.report && (
              <Button variant="default" onClick={handleExportManifest} size="sm">
                <Download className="mr-2 h-4 w-4" />
                Export Manifest
              </Button>
            )}
          </div>
        </div>

        {/* Progress & Meta */}
        <Card className="mb-6">
          <CardContent className="pt-4">
            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4">
              <div>
                <Label className="text-xs text-muted-foreground">Progress</Label>
                <div className="mt-1">
                  <Progress value={Math.round(run.progress * 100)} className="h-2" />
                  <span className="text-sm font-medium">{Math.round(run.progress * 100)}%</span>
                </div>
              </div>
              <div>
                <Label className="text-xs text-muted-foreground">Current Stage</Label>
                <p className="text-sm font-medium mt-1">{run.current_stage || 'Initializing'}</p>
              </div>
              <div>
                <Label className="text-xs text-muted-foreground">Elapsed Time</Label>
                <p className="text-sm font-medium mt-1">
                  {run.started_at ? formatDuration(new Date(run.started_at), run.completed_at ? new Date(run.completed_at) : new Date()) : 'Not started'}
                </p>
              </div>
              <div>
                <Label className="text-xs text-muted-foreground">Created</Label>
                <p className="text-sm font-medium mt-1">{formatDateTime(run.created_at)}</p>
              </div>
              {budget && (
                <div>
                  <Label className="text-xs text-muted-foreground">Model Calls</Label>
                  <p className="text-sm font-medium mt-1">{budget.model_calls} / {budget.max_model_calls}</p>
                </div>
              )}
              {budget && (
                <div>
                  <Label className="text-xs text-muted-foreground">Est. Cost</Label>
                  <p className="text-sm font-medium mt-1">${budget.estimated_cost_usd.toFixed(4)}</p>
                </div>
              )}
            </div>

            {budget && budget.warnings.length > 0 && (
              <div className="mt-4 p-3 bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg">
                <div className="flex items-center gap-2 text-yellow-700 dark:text-yellow-400">
                  <AlertCircle className="h-4 w-4" />
                  <span className="text-sm font-medium">Budget Warnings</span>
                </div>
                <ul className="mt-2 text-sm text-yellow-600 dark:text-yellow-300 space-y-1">
                  {budget.warnings.map((w, i) => (
                    <li key={i} className="flex items-center gap-1">
                      <span>•</span> {w}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Tabs */}
      <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
        <TabsList className="grid w-full grid-cols-4 md:grid-cols-8 gap-1">
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="agents">Agents</TabsTrigger>
          <TabsTrigger value="tasks">Tasks</TabsTrigger>
          <TabsTrigger value="sources">Sources</TabsTrigger>
          <TabsTrigger value="evidence">Evidence</TabsTrigger>
          <TabsTrigger value="claims">Claims</TabsTrigger>
          <TabsTrigger value="contradictions">Contradictions</TabsTrigger>
          <TabsTrigger value="events">Events</TabsTrigger>
        </TabsList>

        {/* Overview Tab */}
        <TabsContent value="overview" className="mt-4 space-y-4">
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {/* Budget Card */}
            {budget && (
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-lg flex items-center gap-2">
                    <Zap className="h-4 w-4" />
                    Budget Status
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div>
                    <div className="flex justify-between text-sm mb-1">
                      <span>Model Calls</span>
                      <span className="font-medium">{budget.model_calls} / {budget.max_model_calls}</span>
                    </div>
                    <Progress value={budget.max_model_calls > 0 ? (budget.model_calls / budget.max_model_calls) * 100 : 0} className="h-1.5" />
                  </div>
                  <div>
                    <div className="flex justify-between text-sm mb-1">
                      <span>Input Tokens</span>
                      <span className="font-medium">{budget.input_tokens.toLocaleString()} / {budget.max_input_tokens.toLocaleString()}</span>
                    </div>
                    <Progress value={budget.max_input_tokens > 0 ? (budget.input_tokens / budget.max_input_tokens) * 100 : 0} className="h-1.5" />
                  </div>
                  <div>
                    <div className="flex justify-between text-sm mb-1">
                      <span>Output Tokens</span>
                      <span className="font-medium">{budget.output_tokens.toLocaleString()} / {budget.max_output_tokens.toLocaleString()}</span>
                    </div>
                    <Progress value={budget.max_output_tokens > 0 ? (budget.output_tokens / budget.max_output_tokens) * 100 : 0} className="h-1.5" />
                  </div>
                  <div>
                    <div className="flex justify-between text-sm mb-1">
                      <span>Tool Calls</span>
                      <span className="font-medium">{budget.tool_calls} / {budget.max_tool_calls}</span>
                    </div>
                    <Progress value={budget.max_tool_calls > 0 ? (budget.tool_calls / budget.max_tool_calls) * 100 : 0} className="h-1.5" />
                  </div>
                  <div>
                    <div className="flex justify-between text-sm mb-1">
                      <span>Sources</span>
                      <span className="font-medium">{budget.sources_found} / {budget.max_sources}</span>
                    </div>
                    <Progress value={budget.max_sources > 0 ? (budget.sources_found / budget.max_sources) * 100 : 0} className="h-1.5" />
                  </div>
                  <div>
                    <div className="flex justify-between text-sm mb-1">
                      <span>Time</span>
                      <span className="font-medium">{budget.execution_time_seconds}s / {budget.max_execution_time_seconds}s</span>
                    </div>
                    <Progress value={budget.max_execution_time_seconds > 0 ? (budget.execution_time_seconds / budget.max_execution_time_seconds) * 100 : 0} className="h-1.5" />
                  </div>
                  <Separator />
                  <div className="flex justify-between">
                    <span className="font-medium">Estimated Cost</span>
                    <span className="font-medium text-primary">${budget.estimated_cost_usd.toFixed(4)}</span>
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Stats Cards */}
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-lg flex items-center gap-2">
                  <FileText className="h-4 w-4" />
                  Research Stats
                </CardTitle>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-4">
                <div>
                  <p className="text-2xl font-bold">{sources.length}</p>
                  <p className="text-sm text-muted-foreground">Sources</p>
                </div>
                <div>
                  <p className="text-2xl font-bold">{evidence.length}</p>
                  <p className="text-sm text-muted-foreground">Evidence</p>
                </div>
                <div>
                  <p className="text-2xl font-bold">{claims.length}</p>
                  <p className="text-sm text-muted-foreground">Claims</p>
                </div>
                <div>
                  <p className="text-2xl font-bold">{contradictions.length}</p>
                  <p className="text-sm text-muted-foreground">Contradictions</p>
                </div>
                <div>
                  <p className="text-2xl font-bold">{tasks.filter(t => t.status === 'completed').length}</p>
                  <p className="text-sm text-muted-foreground">Completed Tasks</p>
                </div>
                <div>
                  <p className="text-2xl font-bold">{tasks.filter(t => t.status === 'failed').length}</p>
                  <p className="text-sm text-muted-foreground">Failed Tasks</p>
                </div>
              </CardContent>
            </Card>

            {/* Report Preview */}
            {run.report && (
              <Card className="md:col-span-2 lg:col-span-3">
                <CardHeader className="pb-2">
                  <CardTitle className="text-lg flex items-center gap-2">
                    <FileText className="h-4 w-4" />
                    Report Preview
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="prose prose-sm max-w-none">
                    <h3 className="text-lg font-semibold mb-2">{run.report.title}</h3>
                    <p className="text-muted-foreground mb-4">{run.report.executive_summary}</p>
                    {run.report.key_findings.length > 0 && (
                      <div>
                        <h4 className="font-medium mb-2">Key Findings</h4>
                        <ul className="list-disc list-inside space-y-1 text-sm">
                          {run.report.key_findings.slice(0, 5).map((finding, i) => (
                            <li key={i}>{finding}</li>
                          ))}
                          {run.report.key_findings.length > 5 && (
                            <li className="text-muted-foreground">... and {run.report.key_findings.length - 5} more</li>
                          )}
                        </ul>
                      </div>
                    )}
                  </div>
                  <div className="mt-4 flex gap-2">
                    <Button variant="outline" size="sm" asChild>
                      <a href={`/research/${runId}/report`}>
                        <Eye className="mr-1 h-3 w-3" />
                        View Full Report
                      </a>
                    </Button>
                    <Button variant="outline" size="sm" onClick={handleExportManifest}>
                      <Download className="mr-1 h-3 w-3" />
                      Export Manifest
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )}

            {/* Evaluation */}
            {run.evaluation && (
              <Card className="md:col-span-2 lg:col-span-3">
                <CardHeader className="pb-2">
                  <CardTitle className="text-lg flex items-center gap-2">
                    <Shield className="h-4 w-4" />
                    Evaluation
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex items-center gap-4">
                    <div className="text-3xl font-bold" style={{ color: run.evaluation.passed ? 'green' : 'red' }}>
                      {run.evaluation.overall_score.toFixed(1)}%
                    </div>
                    <div>
                      <Badge variant={run.evaluation.passed ? 'default' : 'destructive'}>
                        {run.evaluation.passed ? 'Passed' : 'Needs Revision'}
                      </Badge>
                      {run.evaluation.revision_required && (
                        <Badge variant="outline" className="ml-2">Revision Required</Badge>
                      )}
                    </div>
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    {run.evaluation.dimensions.map((dim) => (
                      <div key={dim.dimension} className="p-3 bg-muted/50 rounded-lg">
                        <p className="text-xs text-muted-foreground">{dim.dimension}</p>
                        <p className="font-medium">{dim.score}/{dim.max_score}</p>
                        <Progress value={(dim.score / dim.max_score) * 100} className="h-1.5 mt-1" />
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        </TabsContent>

        {/* Agents Tab */}
        <TabsContent value="agents" className="mt-4">
          <AgentVisualization
            agents={agents}
            tasks={tasks}
            currentStage={run.current_stage}
            showDetails={true}
          />
        </TabsContent>

        {/* Tasks Tab */}
        <TabsContent value="tasks" className="mt-4">
          <Card>
            <CardContent className="pt-0">
              <ScrollArea className="h-[500px]">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Task</TableHead>
                      <TableHead>Agent</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead>Subquestions</TableHead>
                      <TableHead>Dependencies</TableHead>
                      <TableHead>Duration</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {tasks.length > 0 ? (
                      tasks.map((task) => {
                        const status = taskStatusConfig[task.status];
                        const started = task.started_at ? new Date(task.started_at) : null;
                        const completed = task.completed_at ? new Date(task.completed_at) : null;
                        const duration = started && completed ? formatDuration(started, completed) : '-';
                        return (
                          <TableRow key={task.task_id}>
                            <TableCell className="font-mono text-sm">{task.task_id.slice(0, 12)}...</TableCell>
                            <TableCell className="capitalize">{agentTypeLabels[task.agent_type] || task.agent_type}</TableCell>
                            <TableCell>
                              <Badge variant="secondary" className={status.bgColor}>
                                {status.icon}
                                <span className={status.color}>{status.label}</span>
                              </Badge>
                            </TableCell>
                            <TableCell className="text-sm">{task.subquestion_ids.length}</TableCell>
                            <TableCell className="text-sm text-muted-foreground">{task.dependencies.length > 0 ? task.dependencies.join(', ') : '-'}</TableCell>
                            <TableCell className="text-sm">{duration}</TableCell>
                          </TableRow>
                        );
                      })
                    ) : (
                      <TableRow>
                        <TableCell colSpan={6} className="text-center py-8 text-muted-foreground">
                          No tasks yet
                        </TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>
              </ScrollArea>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Sources Tab */}
        <TabsContent value="sources" className="mt-4">
          <Card>
            <CardContent className="pt-0">
              <ScrollArea className="h-[500px]">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Title</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead>Verification</TableHead>
                      <TableHead>Date</TableHead>
                      <TableHead>URL</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {sources.length > 0 ? (
                      sources.map((source) => (
                        <TableRow key={source.id}>
                          <TableCell className="max-w-[300px] truncate font-medium">{source.title}</TableCell>
                          <TableCell className="capitalize">{source.source_type}</TableCell>
                          <TableCell>
                            <Badge variant="secondary" className={
                              source.verification_status === 'verified' ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400' :
                              source.verification_status === 'failed' ? 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400' :
                              'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400'
                            }>
                              {source.verification_status}
                            </Badge>
                          </TableCell>
                          <TableCell className="text-sm">{source.publication_date ? formatDateTime(source.publication_date) : 'Unknown'}</TableCell>
                          <TableCell>
                            <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline flex items-center gap-1">
                              <Link2 className="h-3 w-3" />
                              View
                            </a>
                          </TableCell>
                        </TableRow>
                      ))
                    ) : (
                      <TableRow>
                        <TableCell colSpan={5} className="text-center py-8 text-muted-foreground">
                          No sources discovered yet
                        </TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>
              </ScrollArea>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Evidence Tab */}
        <TabsContent value="evidence" className="mt-4">
          <EvidenceInspector
            evidence={evidence}
            sources={sources}
            claims={claims}
            contradictions={contradictions}
          />
        </TabsContent>

        {/* Claims Tab */}
        <TabsContent value="claims" className="mt-4">
          <Card>
            <CardContent className="pt-0">
              <ScrollArea className="h-[500px]">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Claim</TableHead>
                      <TableHead>Support</TableHead>
                      <TableHead>Supporting Evidence</TableHead>
                      <TableHead>Opposing Evidence</TableHead>
                      <TableHead>Uncertainty</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {claims.length > 0 ? (
                      claims.map((claim) => (
                        <TableRow key={claim.id}>
                          <TableCell className="max-w-[400px] text-sm">{claim.text.slice(0, 200)}...</TableCell>
                          <TableCell>
                            <Badge variant="secondary" className={
                              claim.support_assessment === 'strong' ? 'bg-green-100 text-green-700' :
                              claim.support_assessment === 'moderate' ? 'bg-blue-100 text-blue-700' :
                              claim.support_assessment === 'weak' ? 'bg-yellow-100 text-yellow-700' :
                              claim.support_assessment === 'contradicted' ? 'bg-red-100 text-red-700' :
                              'bg-gray-100 text-gray-700'
                            }>
                              {claim.support_assessment}
                            </Badge>
                          </TableCell>
                          <TableCell className="text-sm">{claim.supporting_evidence_ids.length}</TableCell>
                          <TableCell className="text-sm">{claim.opposing_evidence_ids.length}</TableCell>
                          <TableCell className="text-sm text-muted-foreground">{claim.uncertainty_classification}</TableCell>
                        </TableRow>
                      ))
                    ) : (
                      <TableRow>
                        <TableCell colSpan={5} className="text-center py-8 text-muted-foreground">
                          No claims identified yet
                        </TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>
              </ScrollArea>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Contradictions Tab */}
        <TabsContent value="contradictions" className="mt-4">
          <Card>
            <CardContent className="pt-0">
              {contradictions.length > 0 ? (
                <div className="space-y-4 p-4">
                  {contradictions.map((c) => (
                    <Card key={c.id} className="border-orange-200 dark:border-orange-800">
                      <CardContent className="pt-4">
                        <div className="flex items-start gap-3">
                          <AlertCircle className="h-5 w-5 text-orange-500 mt-0.5" />
                          <div className="flex-1">
                            <div className="flex items-center gap-2 mb-2">
                              <Badge variant="secondary" className="bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400 capitalize">
                                {c.contradiction_type.replace('_', ' ')}
                              </Badge>
                              <Badge variant="outline" className={
                                c.resolution_status === 'resolved' ? 'bg-green-100 text-green-700' :
                                c.resolution_status === 'explained' ? 'bg-blue-100 text-blue-700' :
                                'bg-yellow-100 text-yellow-700'
                              }>
                                {c.resolution_status}
                              </Badge>
                            </div>
                            <p className="text-sm mb-2">{c.explanation}</p>
                            <div className="text-xs text-muted-foreground flex flex-wrap gap-4">
                              <span>Claims: {c.claim_ids.length}</span>
                              <span>Evidence: {c.evidence_ids.length}</span>
                            </div>
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>
              ) : (
                <CardContent className="py-12 text-center text-muted-foreground">
                  <AlertCircle className="mx-auto h-12 w-12 mb-4 opacity-50" />
                  <p>No contradictions detected yet</p>
                </CardContent>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Events Tab */}
        <TabsContent value="events" className="mt-4">
          <Card>
            <CardContent className="pt-0">
              <ScrollArea className="h-[500px]">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Time</TableHead>
                      <TableHead>Stage</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead>Progress</TableHead>
                      <TableHead>Error</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {events.length > 0 ? (
                      [...events].reverse().map((event, i) => (
                        <TableRow key={i}>
                          <TableCell className="text-sm font-mono">{event.updated_at ? formatDateTime(event.updated_at) : 'N/A'}</TableCell>
                          <TableCell>{event.stage}</TableCell>
                          <TableCell>
                            <Badge variant="secondary" className={statusConfig[event.status]?.bgColor || 'bg-gray-100'}>
                              <span className={statusConfig[event.status]?.color || 'text-gray-500'}>
                                {statusConfig[event.status]?.label || event.status}
                              </span>
                            </Badge>
                          </TableCell>
                          <TableCell>
                            <Progress value={event.progress * 100} className="w-24 h-1.5" />
                          </TableCell>
                          <TableCell className="text-red-500 text-sm">{event.error || '-'}</TableCell>
                        </TableRow>
                      ))
                    ) : (
                      <TableRow>
                        <TableCell colSpan={5} className="text-center py-8 text-muted-foreground">
                          No events yet
                        </TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>
              </ScrollArea>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}