'use client';

import { useParams, useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { formatDateTime, formatDuration } from '@/lib/utils';
import { api } from '@/lib/api';
import type { ResearchRun, ResearchReport, ReportSection, Reference } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Progress } from '@/components/ui/progress';
import {
  FileText,
  Search,
  CheckCircle,
  XCircle,
  Clock,
  ExternalLink,
  Download,
  Upload,
  AlertCircle,
  Eye,
  Zap,
  Database,
  Folder,
  Loader2,
} from 'lucide-react';
import { useAuth } from '@/lib/auth';
import { useToast } from '@/hooks/use-toast';
import { useStore } from '@/lib/store';

export default function ResearchReportPage() {
  const params = useParams();
  const router = useRouter();
  const { user } = useAuth();
  const runId = params.runId as string;

  const [report, setReport] = useState<ResearchReport | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedTab, setSelectedTab] = useState<'overview' | 'sections' | 'references' | 'methodology'>('overview');

  const fetchReport = useCallback(async () => {
    try {
      setIsLoading(true);
      const data = await api.getResearch(runId);
      setReport(data.report);
    } catch (err) {
      console.error('Failed to fetch report:', err);
      setError('Failed to load report');
    } finally {
      setIsLoading(false);
    }
  }, [runId]);

  useEffect(() => {
    fetchReport();
  }, [fetchReport]);

  if (isLoading) {
    return (
      <div className="container mx-auto py-8 px-4">
        <div className="flex items-center justify-center h-[60vh]">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="container mx-auto py-8 px-4">
        <Card className="max-w-2xl mx-auto">
          <CardContent className="py-12 text-center">
            <AlertCircle className="mx-auto h-12 w-12 text-red-500 mb-4" />
            <h3 className="text-lg font-medium mb-2">Unable to load report</h3>
            <p className="text-muted-foreground mb-4">{error || 'Report not found'}</p>
            <Button onClick={() => router.push('/research')}>Back to Dashboard</Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  const statusConfig: Record<string, { label: string; color: string }> = {
    completed: { label: 'Completed', color: 'text-green-500' },
    partial: { label: 'Partial', color: 'text-amber-500' },
    failed: { label: 'Failed', color: 'text-red-500' },
  };

  const status = statusConfig[report.generated_at?.includes('error') ? 'failed' : 'completed'] || { label: 'Completed', color: 'text-green-500' };

  return (
    <div className="container mx-auto py-6 px-4">
      {/* Header */}
      <div className="mb-6">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4 mb-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">{report.title}</h1>
            <p className="text-muted-foreground">{formatDateTime(report.generated_at)}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary" className="bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-400">
              {status.label}
            </Badge>
            <Badge variant="outline">
              Research Report
            </Badge>
          </div>
        </div>

        {/* Progress */}
        {report.sections && report.sections.length > 0 && (
          <div className="mt-3">
            <Progress value={100} className="h-2" />
            <span className="text-sm font-medium ml-2">100% complete</span>
          </div>
        )}
      </div>

      {/* Tabs */}
      <Tabs value={selectedTab} onValueChange={setSelectedTab} className="w-full">
        <TabsList className="grid w-full grid-cols-4 md:grid-cols-8 gap-1">
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="sections">Sections</TabsTrigger>
          <TabsTrigger value="references">References</TabsTrigger>
          <TabsTrigger value="methodology">Methodology</TabsTrigger>
        </TabsList>

        {/* Overview Tab */}
        <TabsContent value="overview" className="mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-lg flex items-center gap-2">
                <FileText className="h-4 w-4" />
                Executive Summary
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="prose prose-sm max-w-none text-muted-foreground mb-6">{report.executive_summary}</p>
              <div className="grid grid-cols-2 gap-4 mb-6">
                <div>
                  <p className="text-sm text-muted-foreground">Methodology</p>
                  <p className="font-medium mt-1">{report.methodology}</p>
                </div>
                <div>
                  <p className="text-sm text-muted-foreground">Key Findings</p>
                  <p className="font-medium mt-1">{report.key_findings.length > 0 ? report.key_findings.join('. ') : 'N/A'}</p>
                </div>
              </div>
              <div>
                <p className="text-sm text-muted-foreground">Limitations</p>
                <p className="font-medium mt-1">{report.limitations.length > 0 ? report.limitations.join('. ') : 'N/A'}</p>
              </div>
            </CardContent>
          </Card>

          {/* Report Sections Summary */}
          {report.sections && report.sections.length > 0 && (
            <Card className="mt-6">
              <CardHeader className="pb-2">
                <CardTitle className="text-lg flex items-center gap-2">
                  <Zap className="h-4 w-4" />
                  Report Sections ({report.sections.length})
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 gap-2">
                  {report.sections.map((section, i) => (
                    <div key={section.id} className="p-2 rounded-lg border bg-muted/50 hover:bg-muted/80 transition-colors">
                      <p className="text-xs font-medium text-muted-foreground capitalize">{section.title}</p>
                      <p className="text-xs text-primary truncate max-w-xs-line">{section.content?.slice(0, 80)}...</p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </TabsContent>

        {/* Sections Tab */}
        <TabsContent value="sections" className="mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-lg flex items-center gap-2">
                <FileText className="h-4 w-4" />
                Report Sections
              </CardTitle>
            </CardHeader>
            <CardContent>
              {report.sections && report.sections.length > 0 ? (
                <div className="space-y-4">
                  {report.sections.map((section, i) => (
                    <Card key={section.id} className="border-[var(--primary)]">
                      <CardContent className="pt-4">
                        <div className="flex items-start gap-3">
                          <FileText className="h-5 w-5 text-primary mt-0.5" />
                          <div className="flex-1">
                            <h3 className="font-medium">{section.title}</h3>
                            <p className="text-sm text-muted-foreground mt-1">{section.content || 'No content'}</p>
                          </div>
                          <div className="flex items-center gap-2 text-sm text-muted-foreground">
                            <Button variant="ghost" size="sm" asChild>
                              <ExternalLink className="h-3 w-3" />
                              <a href={`/research/${runId}/report/section/${section.id}`}>View Details</a>
                            </Button>
                            {section.subsections?.length > 0 && (
                              <span className="bg-primary/10 text-primary rounded px-1 py-0.5">
                                +{section.subsections.length} subsections
                              </span>
                            )}
                          </div>
                        </div>
                        {section.subsections?.length > 0 && (
                          <div className="mt-3 p-3 bg-primary/5 rounded">
                            <p className="text-xs font-medium text-primary">Subsections</p>
                            <div className="mt-1 space-y-1">
                              {section.subsections.map((sub, j) => (
                                <div key={sub.id} className="text-xs text-muted-foreground">
                                  <span className="font-medium capitalize">{sub.title}</span>: {sub.content?.slice(0, 60)}...
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </CardContent>
                    </Card>
                  ))}
                </div>
              ) : (
                <p className="text-muted-foreground text-center py-8">
                  No sections in report
                </p>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* References Tab */}
        <TabsContent value="references" className="mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-lg flex items-center gap-2">
                <ExternalLink className="h-4 w-4" />
                References ({report.references?.length || 0})
              </CardTitle>
            </CardHeader>
            <CardContent>
              {report.references && report.references.length > 0 ? (
                <div className="space-y-3 max-h-[500px] overflow-y-auto">
                  {report.references.map((ref, i) => (
                    <div key={ref.id} className="p-3 rounded-lg border bg-muted/50 hover:bg-muted/80 transition-colors">
                      <div className="flex items-start gap-3">
                        <Folder className="h-4 w-5 text-primary mt-1" />
                        <div className="flex-1 min-w-0">
                          <h4 className="font-medium capitalize truncate max-w-xs-line">{ref.title}</h4>
                          <p className="text-xs text-muted-foreground line-clamp-2">{ref.url}</p>
                        </div>
                        <div className="flex-shrink-0 text-xs text-muted-foreground">
                          {ref.authors?.length > 0 ? ref.authors.join(', ') : 'Unknown'}
                          {ref.publication_date && ` • ${formatDateTime(ref.publication_date)}`}
                        </div>
                      </div>
                      <div className="mt-2 flex gap-2">
                        <Button variant="ghost" size="sm" asChild>
                          <Download className="h-3 w-3" />
                          <a href={ref.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
                            Download
                          </a>
                        </Button>
                        <Button variant="ghost" size="sm" asChild>
                          <Eye className="h-3 w-3" />
                          <a href={`/research/${runId}/reference/${ref.id}`} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
                            View
                          </a>
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-muted-foreground text-center py-8">
                  No references in report
                </p>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Methodology Tab */}
        <TabsContent value="methodology" className="mt-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-lg flex items-center gap-2">
                <Database className="h-4 w-4" />
                Methodology
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="prose prose-sm max-w-none text-muted-foreground">
                {report.methodology || 'Methodology not specified'}
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}