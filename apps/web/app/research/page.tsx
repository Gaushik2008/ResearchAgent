'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import { formatDateTime, formatDuration } from '@/lib/utils';
import { api } from '@/lib/api';
import type { ResearchRun, ResearchStatus, ResearchMode } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import {
  Search,
  Brain,
  Clock,
  CheckCircle,
  XCircle,
  AlertCircle,
  PauseCircle,
  ArrowRight,
  Plus,
  Filter,
  ChevronLeft,
  ChevronRight,
  Shield,
} from 'lucide-react';
import { useAuth } from '@/lib/auth';
import { toast } from '@/hooks/use-toast';

const statusConfig: Record<ResearchStatus, { label: string; icon: React.ReactNode; color: string }> = {
  created: { label: 'Created', icon: <Clock className="h-3 w-3" />, color: 'bg-gray-500' },
  queued: { label: 'Queued', icon: <Clock className="h-3 w-3" />, color: 'bg-gray-500' },
  planning: { label: 'Planning', icon: <Brain className="h-3 w-3" />, color: 'bg-blue-500' },
  researching: { label: 'Researching', icon: <Search className="h-3 w-3" />, color: 'bg-yellow-500' },
  verifying: { label: 'Verifying', icon: <Shield className="h-3 w-3" />, color: 'bg-orange-500' },
  synthesizing: { label: 'Synthesizing', icon: <Brain className="h-3 w-3" />, color: 'bg-purple-500' },
  writing: { label: 'Writing', icon: <Search className="h-3 w-3" />, color: 'bg-indigo-500' },
  evaluating: { label: 'Evaluating', icon: <CheckCircle className="h-3 w-3" />, color: 'bg-teal-500' },
  revising: { label: 'Revising', icon: <AlertCircle className="h-3 w-3" />, color: 'bg-pink-500' },
  completed: { label: 'Completed', icon: <CheckCircle className="h-3 w-3" />, color: 'bg-green-500' },
  failed: { label: 'Failed', icon: <XCircle className="h-3 w-3" />, color: 'bg-red-500' },
  partial: { label: 'Partial', icon: <AlertCircle className="h-3 w-3" />, color: 'bg-amber-500' },
  cancelled: { label: 'Cancelled', icon: <PauseCircle className="h-3 w-3" />, color: 'bg-gray-500' },
  interrupted: { label: 'Interrupted', icon: <PauseCircle className="h-3 w-3" />, color: 'bg-gray-500' },
  budget_exhausted: { label: 'Budget Exhausted', icon: <AlertCircle className="h-3 w-3" />, color: 'bg-red-500' },
};

const modeConfig: Record<ResearchMode, { label: string; color: string }> = {
  quick: { label: 'Quick', color: 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-400' },
  standard: { label: 'Standard', color: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400' },
  deep: { label: 'Deep', color: 'bg-purple-100 text-purple-800 dark:bg-purple-900/30 dark:text-purple-400' },
};

export default function ResearchDashboard() {
  const { user, isLoading: authLoading } = useAuth();
  const [page, setPage] = useState(0);
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [searchQuery, setSearchQuery] = useState('');
  const pageSize = 10;

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['research', page, statusFilter, searchQuery],
    queryFn: async () => {
      const params: { skip: number; limit: number; status?: string } = {
        skip: page * pageSize,
        limit: pageSize,
      };
      if (statusFilter) params.status = statusFilter;
      const result = await api.listResearch(params);
      return result as ResearchRun[];
    },
    enabled: !authLoading && !!user,
  });

  const handleDelete = async (runId: string) => {
    if (!confirm('Are you sure you want to delete this research run?')) return;
    try {
      await api.deleteResearch(runId);
      toast({ title: 'Deleted', description: 'Research run deleted successfully' });
      refetch();
    } catch (err) {
      toast({ title: 'Error', description: 'Failed to delete research run', variant: 'destructive' });
    }
  };

  const filteredRuns = data?.filter((run) =>
    run.question.toLowerCase().includes(searchQuery.toLowerCase())
  ) || [];

  const terminalStatuses: ResearchStatus[] = ['completed', 'failed', 'partial', 'cancelled', 'interrupted', 'budget_exhausted'];

  if (authLoading) {
    return (
      <div className="flex h-[calc(100vh-4rem)] items-center justify-center">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex h-[calc(100vh-4rem)] items-center justify-center">
        <Card className="w-full max-w-md">
          <CardHeader className="text-center">
            <CardTitle>Sign in to view your research</CardTitle>
            <CardDescription>You need to be authenticated to access the research dashboard.</CardDescription>
          </CardHeader>
          <CardContent className="flex justify-center">
            <Button asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="container mx-auto py-8 px-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-8">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Research Dashboard</h1>
          <p className="text-muted-foreground mt-1">Manage and monitor your research runs</p>
        </div>
        <Button asChild>
          <Link href="/research/new">
            <Plus className="mr-2 h-4 w-4" />
            New Research
          </Link>
        </Button>
      </div>

      {/* Filters */}
      <Card className="mb-6">
        <CardContent className="pt-4">
          <div className="flex flex-col sm:flex-row gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              <input
                type="text"
                placeholder="Search research questions..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-10 pr-4 py-2 border border-input rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            <div className="flex gap-2">
              <Tabs value={statusFilter} onValueChange={setStatusFilter}>
                <TabsList>
                  <TabsTrigger value="">All</TabsTrigger>
                  <TabsTrigger value="planning">Planning</TabsTrigger>
                  <TabsTrigger value="researching">Researching</TabsTrigger>
                  <TabsTrigger value="completed">Completed</TabsTrigger>
                  <TabsTrigger value="failed">Failed</TabsTrigger>
                </TabsList>
              </Tabs>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Research Table */}
      <Card>
        {isLoading ? (
          <CardContent className="py-12 text-center">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary mx-auto" />
          </CardContent>
        ) : error ? (
          <CardContent className="py-12 text-center text-red-500">
            Failed to load research runs. <Button variant="link" onClick={() => refetch()}>Retry</Button>
          </CardContent>
        ) : filteredRuns.length === 0 ? (
          <CardContent className="py-12 text-center">
            <Search className="mx-auto h-12 w-12 text-muted-foreground mb-4" />
            <h3 className="text-lg font-medium mb-2">No research runs found</h3>
            <p className="text-muted-foreground mb-4">
              {searchQuery || statusFilter ? 'Try adjusting your filters' : 'Start your first research project'}
            </p>
            {!searchQuery && !statusFilter && (
              <Button asChild>
                <Link href="/research/new">
                  <Plus className="mr-2 h-4 w-4" />
                  New Research
                </Link>
              </Button>
            )}
          </CardContent>
        ) : (
          <>
            <ScrollArea className="h-[600px]">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-[40%]">Question</TableHead>
                    <TableHead className="w-[10%]">Mode</TableHead>
                    <TableHead className="w-[15%]">Status</TableHead>
                    <TableHead className="w-[10%]">Progress</TableHead>
                    <TableHead className="w-[15%]">Updated</TableHead>
                    <TableHead className="w-[10%]">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredRuns.map((run) => {
                    const status = statusConfig[run.status] || { label: run.status, icon: null, color: 'bg-gray-500' };
                    const mode = modeConfig[run.mode];
                    const isTerminal = terminalStatuses.includes(run.status);

                    return (
                      <TableRow key={run.id} className="hover:bg-accent/50 transition-colors">
                        <TableCell className="font-medium max-w-[400px] truncate">
                          <Link href={`/research/${run.id}`} className="hover:underline">
                            {run.question}
                          </Link>
                        </TableCell>
                        <TableCell>
                          <Badge className={mode.color}>{mode.label}</Badge>
                        </TableCell>
                        <TableCell>
                          <Badge className="gap-1" variant="secondary">
                            <span className={`h-2 w-2 rounded-full ${status.color}`} />
                            {status.label}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <div className="w-full max-w-[100px]">
                            <div className="h-2 bg-secondary rounded-full overflow-hidden">
                              <div
                                className="h-full bg-primary transition-all duration-300"
                                style={{ width: `${Math.round(run.progress * 100)}%` }}
                              />
                            </div>
                            <span className="text-xs text-muted-foreground">{Math.round(run.progress * 100)}%</span>
                          </div>
                        </TableCell>
                        <TableCell className="text-sm text-muted-foreground">
                          {run.updated_at ? formatDateTime(run.updated_at) : formatDateTime(run.created_at)}
                        </TableCell>
                        <TableCell>
                          <div className="flex items-center gap-2">
                            <Button
                              variant="ghost"
                              size="icon"
                              asChild
                              disabled={!isTerminal && run.status !== 'failed'}
                            >
                              <Link href={`/research/${run.id}`}>
                                <ArrowRight className="h-4 w-4" />
                              </Link>
                            </Button>
                            {run.status === 'failed' && (
                              <Button variant="ghost" size="icon" onClick={() => refetch()}>
                                <ChevronLeft className="h-4 w-4" />
                              </Button>
                            )}
                            <Button variant="ghost" size="icon" onClick={() => handleDelete(run.id)} className="text-red-500 hover:text-red-600">
                              <XCircle className="h-4 w-4" />
                            </Button>
                          </div>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </ScrollArea>

            {/* Pagination */}
            <CardContent className="flex items-center justify-between py-4 border-t">
              <p className="text-sm text-muted-foreground">
                Showing {page * pageSize + 1} to {Math.min((page + 1) * pageSize, (data?.length || 0) + page * pageSize)} results
              </p>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  disabled={page === 0}
                >
                  <ChevronLeft className="h-4 w-4 mr-1" />
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => p + 1)}
                  disabled={filteredRuns.length < pageSize}
                >
                  Next
                  <ChevronRight className="h-4 w-4 ml-1" />
                </Button>
              </div>
            </CardContent>
          </>
        )}
      </Card>
    </div>
  );
}