'use client';

import { useState, useMemo } from 'react';
import type { EvidenceRecord, SourceRecord, ClaimRecord, ContradictionRecord } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Separator } from '@/components/ui/separator';
import { Progress } from '@/components/ui/progress';
import { formatDateTime } from '@/lib/utils';
import {
  Search,
  Filter,
  X,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  Link2,
  Shield,
  AlertCircle,
  CheckCircle,
  XCircle,
  Eye,
  Zap,
  Database,
} from 'lucide-react';

interface EvidenceInspectorProps {
  evidence: EvidenceRecord[];
  sources: SourceRecord[];
  claims: ClaimRecord[];
  contradictions: ContradictionRecord[];
  className?: string;
}

export function EvidenceInspector({
  evidence,
  sources,
  claims,
  contradictions,
  className = '',
}: EvidenceInspectorProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [filterStatus, setFilterStatus] = useState<string>('all');
  const [filterType, setFilterType] = useState<string>('all');
  const [selectedEvidenceId, setSelectedEvidenceId] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const pageSize = 20;

  // Create lookup maps
  const sourceMap = useMemo(() => {
    const map = new Map<string, SourceRecord>();
    sources.forEach((s) => map.set(s.id, s));
    return map;
  }, [sources]);

  const claimMap = useMemo(() => {
    const map = new Map<string, ClaimRecord>();
    claims.forEach((c) => map.set(c.id, c));
    return map;
  }, [claims]);

  // Filter evidence
  const filteredEvidence = useMemo(() => {
    return evidence.filter((e) => {
      const matchesSearch =
        e.excerpt.toLowerCase().includes(searchQuery.toLowerCase()) ||
        e.location.toLowerCase().includes(searchQuery.toLowerCase()) ||
        e.claim_ids.some((cid) => claimMap.get(cid)?.text.toLowerCase().includes(searchQuery.toLowerCase()));

      const matchesStatus = filterStatus === 'all' || e.verification_status === filterStatus;
      const matchesType = filterType === 'all' || (sourceMap.get(e.source_id)?.source_type === filterType);

      return matchesSearch && matchesStatus && matchesType;
    });
  }, [evidence, searchQuery, filterStatus, filterType, sourceMap, claimMap]);

  const paginatedEvidence = filteredEvidence.slice(page * pageSize, (page + 1) * pageSize);

  // Get unique source types for filter
  const sourceTypes = useMemo(() => {
    const types = new Set<string>();
    sources.forEach((s) => types.add(s.source_type));
    return Array.from(types).sort();
  }, [sources]);

  // Evidence status config
  const statusConfig: Record<string, { label: string; color: string; icon: React.ReactNode }> = {
    verified: { label: 'Verified', color: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400', icon: <CheckCircle className="h-3 w-3" /> },
    unverified: { label: 'Unverified', color: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400', icon: <AlertCircle className="h-3 w-3" /> },
    contradicted: { label: 'Contradicted', color: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400', icon: <XCircle className="h-3 w-3" /> },
  };

  const sourceTypeConfig: Record<string, { label: string; icon: React.ReactNode; color: string }> = {
    web: { label: 'Web', icon: <Link2 className="h-3 w-3" />, color: 'text-blue-500' },
    academic: { label: 'Academic', icon: <FileText className="h-3 w-3" />, color: 'text-green-500' },
    data: { label: 'Data', icon: <Database className="h-3 w-3" />, color: 'text-orange-500' },
    primary: { label: 'Primary', icon: <Shield className="h-3 w-3" />, color: 'text-purple-500' },
    secondary: { label: 'Secondary', icon: <FileText className="h-3 w-3" />, color: 'text-gray-500' },
  };

  // Get related claims for evidence
  const getRelatedClaims = (evidence: EvidenceRecord): ClaimRecord[] => {
    return evidence.claim_ids.map((cid) => claimMap.get(cid)).filter((c): c is ClaimRecord => c !== undefined);
  };

  // Get source for evidence
  const getSource = (evidence: EvidenceRecord): SourceRecord | undefined => {
    return sourceMap.get(evidence.source_id);
  };

  return (
    <div className={`space-y-4 ${className}`}>
      {/* Filters */}
      <Card>
        <CardContent className="pt-4">
          <div className="flex flex-col sm:flex-row gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search evidence excerpts, locations, or related claims..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-10"
              />
            </div>
            <div className="flex gap-2">
              <Select value={filterStatus} onValueChange={setFilterStatus}>
                <SelectTrigger className="w-[160px]">
                  <SelectValue placeholder="All Status" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Status</SelectItem>
                  <SelectItem value="verified">Verified</SelectItem>
                  <SelectItem value="unverified">Unverified</SelectItem>
                  <SelectItem value="contradicted">Contradicted</SelectItem>
                </SelectContent>
              </Select>
              <Select value={filterType} onValueChange={setFilterType}>
                <SelectTrigger className="w-[160px]">
                  <SelectValue placeholder="All Types" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Types</SelectItem>
                  {sourceTypes.map((type) => (
                    <SelectItem key={type} value={type}>
                      {sourceTypeConfig[type]?.label || type}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Evidence Table */}
      <Card>
        <CardHeader className="pb-2 flex flex-row items-center justify-between">
          <CardTitle className="text-lg flex items-center gap-2">
            <Zap className="h-4 w-4" />
            Evidence ({filteredEvidence.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="pt-0">
          {paginatedEvidence.length > 0 ? (
            <>
              <ScrollArea className="h-[500px]">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-[35%]">Excerpt</TableHead>
                      <TableHead className="w-[15%]">Source</TableHead>
                      <TableHead className="w-[10%]">Claims</TableHead>
                      <TableHead className="w-[10%]">Supports</TableHead>
                      <TableHead className="w-[10%]">Confidence</TableHead>
                      <TableHead className="w-[10%]">Status</TableHead>
                      <TableHead className="w-[10%]">Actions</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {paginatedEvidence.map((e) => {
                      const source = getSource(e);
                      const relatedClaims = getRelatedClaims(e);
                      const status = statusConfig[e.verification_status] || statusConfig.unverified;
                      const sourceType = sourceTypeConfig[source?.source_type || 'web'] || { label: 'Unknown', icon: <FileText className="h-3 w-3" /> };

                      return (
                        <TableRow key={e.id} className="hover:bg-accent/50 transition-colors cursor-pointer" onClick={() => setSelectedEvidenceId(e.id)}>
                          <TableCell className="max-w-[400px] text-sm pr-4">
                            <p className="truncate max-w-xs-line">{e.excerpt.slice(0, 200)}...</p>
                            <p className="text-xs text-muted-foreground">{e.location}</p>
                          </TableCell>
                          <TableCell>
                            <div className="flex items-center gap-1">
                              <span className={sourceTypeConfig[source?.source_type || 'web']?.color}>
                                {sourceType.icon}
                              </span>
                              <span className="text-xs capitalize">{source?.source_type || 'web'}</span>
                            </div>
                            {source && (
                              <p className="text-xs text-muted-foreground truncate max-w-xs-line">{source.title}</p>
                            )}
                          </TableCell>
                          <TableCell className="text-sm">
                            <Badge variant="outline" className="text-xs">
                              {relatedClaims.length}
                            </Badge>
                            {relatedClaims.length > 0 && (
                              <div className="text-xs text-muted-foreground mt-0.5">
                                {relatedClaims.map((c) => c.id.slice(0, 8)).join(', ')}
                              </div>
                            )}
                          </TableCell>
                          <TableCell>
                            <Badge variant={e.supports_claim ? 'default' : 'outline'}>
                              {e.supports_claim ? 'Supports' : 'Opposes'}
                            </Badge>
                          </TableCell>
                          <TableCell>
                            <div className="w-24">
                              <Progress value={e.confidence * 100} className="h-1.5" />
                              <span className="text-xs ml-1">{(e.confidence * 100).toFixed(0)}%</span>
                            </div>
                          </TableCell>
                          <TableCell>
                            <Badge variant="secondary" className={status.color}>
                              {status.icon}
                              <span className="capitalize">{status.label}</span>
                            </Badge>
                          </TableCell>
                          <TableCell>
                            <div className="flex items-center gap-1">
                              <Button variant="ghost" size="icon" onClick={(ev) => { ev.stopPropagation(); setSelectedEvidenceId(e.id); }}>
                                <Eye className="h-3 w-3" />
                              </Button>
                              {source && (
                                <Button variant="ghost" size="icon" onClick={(ev) => { ev.stopPropagation(); window.open(source.url, '_blank'); }}>
                                  <ExternalLink className="h-3 w-3" />
                                </Button>
                              )}
                            </div>
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </ScrollArea>

              {/* Pagination */}
              {filteredEvidence.length > pageSize && (
                <CardContent className="flex items-center justify-between py-4 border-t">
                  <p className="text-sm text-muted-foreground">
                    Showing {page * pageSize + 1} to {Math.min((page + 1) * pageSize, filteredEvidence.length)} of {filteredEvidence.length}
                  </p>
                  <div className="flex gap-2">
                    <Button variant="outline" size="sm" onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page === 0}>
                      <ChevronLeft className="h-4 w-4 mr-1" />
                      Previous
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => setPage((p) => p + 1)} disabled={paginatedEvidence.length < pageSize}>
                      Next
                      <ChevronRight className="h-4 w-4 ml-1" />
                    </Button>
                  </div>
                </CardContent>
              )}
            </>
          ) : (
            <CardContent className="py-12 text-center text-muted-foreground">
              <AlertCircle className="mx-auto h-12 w-12 mb-4 opacity-50" />
              <p>No evidence matches your filters</p>
            </CardContent>
          )}
        </CardContent>
      </Card>

      {/* Evidence Detail Modal */}
      {selectedEvidenceId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-4xl max-h-[80vh] flex flex-col">
            <CardHeader className="flex-shrink-0 border-b">
              <div className="flex items-center justify-between">
                <CardTitle>Evidence Detail</CardTitle>
                <Button variant="ghost" size="icon" onClick={() => setSelectedEvidenceId(null)}>
                  <X className="h-4 w-4" />
                </Button>
              </div>
            </CardHeader>
            <CardContent className="flex-1 overflow-y-auto p-0">
              {(() => {
                const e = evidence.find((ev) => ev.id === selectedEvidenceId);
                if (!e) return null;
                const source = getSource(e);
                const relatedClaims = getRelatedClaims(e);

                return (
                  <div className="p-4 space-y-4">
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="secondary" className={statusConfig[e.verification_status]?.color || ''}>
                        {statusConfig[e.verification_status]?.icon}
                        {statusConfig[e.verification_status]?.label || e.verification_status}
                      </Badge>
                      {source && (
                        <Badge variant="outline">
                          {sourceTypeConfig[source.source_type]?.icon}
                          {source.source_type}
                        </Badge>
                      )}
                      <Badge variant={e.supports_claim ? 'default' : 'outline'}>
                        {e.supports_claim ? 'Supports' : 'Opposes'}
                      </Badge>
                    </div>

                    <Separator />

                    <div>
                      <Label>Excerpt</Label>
                      <p className="mt-1 whitespace-pre-wrap bg-muted/50 p-3 rounded">{e.excerpt}</p>
                    </div>

                    <div>
                      <Label>Location in Source</Label>
                      <p className="mt-1 font-mono text-sm">{e.location}</p>
                    </div>

                    {source && (
                      <div>
                        <Label>Source</Label>
                        <div className="mt-1 space-y-1">
                          <p className="font-medium">{source.title}</p>
                          <p className="text-sm text-muted-foreground">{source.url}</p>
                          <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                            <span>Authors: {source.authors.join(', ') || 'Unknown'}</span>
                            <span>Publisher: {source.publisher}</span>
                            <span>Published: {source.publication_date ? formatDateTime(source.publication_date) : 'Unknown'}</span>
                            <span>Retrieved: {formatDateTime(source.retrieval_date)}</span>
                            <span>Type: {source.source_type}</span>
                          </div>
                        </div>
                      </div>
                    )}

                    {relatedClaims.length > 0 && (
                      <div>
                        <Label>Related Claims ({relatedClaims.length})</Label>
                        <div className="mt-1 space-y-2">
                          {relatedClaims.map((claim) => (
                            <Card key={claim.id} className="bg-muted/50">
                              <CardContent className="pt-2 pb-2">
                                <p className="text-sm">{claim.text}</p>
                                <div className="flex flex-wrap gap-1 mt-1">
                                  <Badge variant="secondary" className={
                                    claim.support_assessment === 'strong' ? 'bg-green-100 text-green-700' :
                                    claim.support_assessment === 'moderate' ? 'bg-blue-100 text-blue-700' :
                                    claim.support_assessment === 'weak' ? 'bg-yellow-100 text-yellow-700' :
                                    claim.support_assessment === 'contradicted' ? 'bg-red-100 text-red-700' :
                                    'bg-gray-100 text-gray-700'
                                  }>
                                    {claim.support_assessment}
                                  </Badge>
                                  <Badge variant="outline">
                                    Uncertainty: {claim.uncertainty_classification}
                                  </Badge>
                                </div>
                              </CardContent>
                            </Card>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="flex gap-2">
                      <Button variant="outline" onClick={() => setSelectedEvidenceId(null)}>Close</Button>
                      {source && (
                        <Button variant="default" asChild>
                          <ExternalLink className="mr-1 h-3 w-3" />
                          <a href={source.url} target="_blank" rel="noopener noreferrer">Open Source</a>
                        </Button>
                      )}
                    </div>
                  </div>
                );
              })()}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

export default EvidenceInspector;