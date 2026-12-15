// Shared TypeScript contracts for ResearchAgent
// These types are shared between frontend and backend

export type UUID = string & { readonly __brand: unique symbol };

export type ISODateTime = string & { readonly __brand: unique symbol };

// ============================================================================
// Research Request/Response
// ============================================================================

export type ResearchMode = 'quick' | 'standard' | 'deep';

export interface ResearchRequest {
  question: string;
  mode: ResearchMode;
  max_sources?: number;
  max_time_seconds?: number;
}

export interface ResearchRunResponse {
  id: UUID;
  question: string;
  mode: ResearchMode;
  status: ResearchStatus;
  created_at: ISODateTime;
  updated_at: ISODateTime;
  completed_at?: ISODateTime;
  progress: number;
  current_stage?: string;
}

export interface ResearchRunDetail extends ResearchRunResponse {
  plan?: ResearchPlan;
  budget_usage?: BudgetUsage;
  error?: string;
}

export interface ResearchListResponse {
  runs: ResearchRunResponse[];
  total: number;
  page: number;
  page_size: number;
}

export type ResearchStatus =
  | 'created'
  | 'planning'
  | 'researching'
  | 'verifying'
  | 'synthesizing'
  | 'writing'
  | 'evaluating'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'partial'
  | 'interrupted'
  | 'budget_exhausted';

// ============================================================================
// Research Plan
// ============================================================================

export interface ResearchSubquestion {
  id: string;
  question: string;
  rationale: string;
  priority: number;
  required_evidence_types: string[];
}

export interface ResearchTaskPlan {
  id: string;
  name: string;
  description: string;
  agent_type: AgentType;
  subquestion_ids: string[];
  dependencies: string[];
  priority: number;
  estimated_sources: number;
}

export type AgentType =
  | 'web_researcher'
  | 'academic_researcher'
  | 'data_researcher'
  | 'source_verifier'
  | 'evidence_analyst'
  | 'report_writer'
  | 'critic';

export interface ResearchPlan {
  objective: string;
  research_questions: ResearchSubquestion[];
  tasks: ResearchTaskPlan[];
  constraints: Record<string, unknown>;
  completion_criteria: string[];
}

// ============================================================================
// Sources and Evidence
// ============================================================================

export interface SourceRecord {
  id: UUID;
  run_id: UUID;
  canonical_url: string;
  title?: string;
  authors?: string[];
  publisher?: string;
  publication_date?: ISODateTime;
  retrieved_at: ISODateTime;
  source_type: 'web' | 'academic' | 'data';
  doi?: string;
  content_hash: string;
  retrieval_status: string;
  metadata?: Record<string, unknown>;
  verified?: boolean;
  credibility_factors?: Record<string, number>;
}

export interface EvidenceRecord {
  id: UUID;
  run_id: UUID;
  source_id: UUID;
  content_excerpt: string;
  location?: string;
  extraction_method: string;
  verification_status: 'unverified' | 'verified' | 'partial' | 'failed';
  limitations?: string;
  created_at: ISODateTime;
}

export interface ClaimRecord {
  id: UUID;
  run_id: UUID;
  evidence_id: UUID;
  claim_text: string;
  claim_type: 'factual' | 'numerical' | 'comparative';
  confidence: number;
  supporting_evidence_ids: UUID[];
  opposing_evidence_ids: UUID[];
  citation_ids: UUID[];
  created_at: ISODateTime;
}

export interface ContradictionRecord {
  id: UUID;
  description: string;
  claim_ids: UUID[];
  evidence_ids: UUID[];
  severity: 'minor' | 'moderate' | 'major';
  resolution?: string;
}

// ============================================================================
// Report
// ============================================================================

export interface ResearchReport {
  title: string;
  research_question: string;
  research_scope: string;
  executive_summary: string;
  methodology: string;
  key_findings: string[];
  evidence_analysis: string;
  contradictory_findings: string;
  limitations: string;
  conclusion: string;
  references: Reference[];
  appendices: Appendix[];
  metadata: ReportMetadata;
}

export interface Reference {
  id: number;
  source_id: string;
  title: string;
  authors: string[];
  publisher?: string;
  publication_date?: ISODateTime;
  url: string;
  doi?: string;
  source_type: string;
  retrieved_at: ISODateTime;
}

export interface Appendix {
  title: string;
  content: string;
  type: 'table' | 'figure' | 'raw_data' | 'methodology_detail';
}

export interface ReportMetadata {
  generated_at: ISODateTime;
  model_used: string;
  total_sources: number;
  total_claims: number;
  total_evidence: number;
  research_mode: ResearchMode;
  revision_count: number;
}

export type ExportFormat = 'markdown' | 'pdf' | 'json';

// ============================================================================
// Budget and Monitoring
// ============================================================================

export interface BudgetUsage {
  model_calls: number;
  input_tokens: number;
  output_tokens: number;
  tool_calls: number;
  sources_retrieved: number;
  elapsed_seconds: number;
  estimated_cost_usd: number;
}

export interface BudgetLimits {
  max_model_calls: number;
  max_input_tokens: number;
  max_output_tokens: number;
  max_tool_calls: number;
  max_concurrent_tasks: number;
  max_sources: number;
  max_execution_time_seconds: number;
  max_agent_retries: number;
  max_report_revisions: number;
  max_estimated_cost_usd: number;
}

export interface TraceEvent {
  id: UUID;
  run_id: UUID;
  task_id?: UUID;
  agent_id?: string;
  event_type: string;
  timestamp: ISODateTime;
  duration_ms?: number;
  status: 'started' | 'completed' | 'failed' | 'retrying';
  model?: string;
  tool_name?: string;
  token_usage?: {
    input: number;
    output: number;
  };
  retry_count: number;
  error_category?: string;
  payload?: Record<string, unknown>;
}

// ============================================================================
// Evaluation
// ============================================================================

export interface EvaluationDimension {
  name: string;
  score: number;
  passed: boolean;
  issues: string[];
  details: string;
}

export interface EvaluationResult {
  overall_result: 'pass' | 'fail' | 'partial';
  dimension_results: EvaluationDimension[];
  hard_gate_results: Record<string, boolean>;
  issues: string[];
  revision_requests: RevisionRequest[];
  needs_revision: boolean;
}

export interface RevisionRequest {
  type: 'hard_gate_failure' | 'dimension_failure';
  gate?: string;
  dimension?: string;
  action: string;
  priority: 'critical' | 'high' | 'medium' | 'low';
}

// ============================================================================
// Configuration
// ============================================================================

export interface ModelConfig {
  fast_model: string;
  strong_model: string;
  provider_base_url: string;
  has_api_key: boolean;
}

export interface ResearchConfig {
  max_model_calls: number;
  max_input_tokens: number;
  max_output_tokens: number;
  max_tool_calls: number;
  max_concurrent_tasks: number;
  max_sources: number;
  max_execution_time_seconds: number;
  max_agent_retries: number;
  max_report_revisions: number;
  max_estimated_cost_usd: number;
}

export interface ServicesConfig {
  has_tavily: boolean;
  has_brave_search: boolean;
  has_arxiv: boolean;
  has_openalex: boolean;
  has_crossref: boolean;
}

// ============================================================================
// SSE Events
// ============================================================================

export type SSEEventType =
  | 'run.created'
  | 'plan.completed'
  | 'agent.started'
  | 'agent.progress'
  | 'tool.started'
  | 'tool.completed'
  | 'source.discovered'
  | 'evidence.verified'
  | 'claim.disputed'
  | 'report.drafted'
  | 'evaluation.completed'
  | 'run.completed'
  | 'run.failed'
  | 'run.cancelled';

export interface SSEEvent {
  id: string;
  run_id: UUID;
  type: SSEEventType;
  timestamp: ISODateTime;
  payload: Record<string, unknown>;
}

// ============================================================================
// Authentication
// ============================================================================

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
}

export interface UserResponse {
  id: UUID;
  email: string;
  full_name?: string;
  is_active: boolean;
  created_at: ISODateTime;
}

export interface RegisterRequest {
  email: string;
  password: string;
  full_name?: string;
}

export interface LoginRequest {
  username: string;
  password: string;
}