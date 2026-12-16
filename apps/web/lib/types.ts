export type ResearchMode = 'quick' | 'standard' | 'deep';

export type ResearchStatus =
  | 'created'
  | 'queued'
  | 'planning'
  | 'researching'
  | 'verifying'
  | 'synthesizing'
  | 'writing'
  | 'evaluating'
  | 'revising'
  | 'completed'
  | 'failed'
  | 'partial'
  | 'cancelled'
  | 'interrupted'
  | 'budget_exhausted';

export interface ResearchRun {
  id: string;
  question: string;
  mode: ResearchMode;
  status: ResearchStatus;
  progress: number;
  current_stage: string;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  completed_at: string | null;
  report?: ResearchReport;
  evaluation?: ResearchEvaluation;
  error?: string | null;
}

export interface ResearchCreate {
  question: string;
  mode: ResearchMode;
  config?: Record<string, unknown>;
}

export interface ResearchListParams {
  skip?: number;
  limit?: number;
  status?: string;
}

export interface SSEEvent {
  run_id: string;
  status: ResearchStatus;
  progress: number;
  stage: string;
  updated_at?: string;
  error?: string;
}

export interface ResearchReport {
  title: string;
  executive_summary: string;
  methodology: string;
  key_findings: string[];
  sections: ReportSection[];
  references: Reference[];
  limitations: string[];
  generated_at: string;
}

export interface ReportSection {
  id: string;
  title: string;
  content: string;
  evidence_refs: string[];
  subsections?: ReportSection[];
}

export interface Reference {
  id: string;
  title: string;
  url: string;
  authors: string[];
  publisher: string;
  publication_date: string;
  source_type: string;
  doi?: string;
  arxiv_id?: string;
}

export interface ResearchEvaluation {
  overall_score: number;
  dimensions: EvaluationDimension[];
  passed: boolean;
  revision_required: boolean;
  revision_focus: string[];
  evaluated_at: string;
}

export interface EvaluationDimension {
  dimension: string;
  score: number;
  max_score: number;
  findings: string;
  evidence_quality: string;
  recommendation: string;
}

export interface SourceRecord {
  id: string;
  title: string;
  url: string;
  authors: string[];
  publisher: string;
  publication_date: string;
  retrieval_date: string;
  source_type: string;
  doi?: string;
  arxiv_id?: string;
  content_hash: string;
  verification_status: 'verified' | 'unverified' | 'failed';
  assessment_reasons: string[];
  known_limitations: string[];
}

export interface EvidenceRecord {
  id: string;
  source_id: string;
  claim_ids: string[];
  excerpt: string;
  location: string;
  supports_claim: boolean;
  confidence: number;
  verification_status: 'verified' | 'unverified' | 'contradicted';
}

export interface ClaimRecord {
  id: string;
  text: string;
  supporting_evidence_ids: string[];
  opposing_evidence_ids: string[];
  support_assessment: 'strong' | 'moderate' | 'weak' | 'contradicted' | 'unsupported';
  uncertainty_classification: string;
}

export interface ContradictionRecord {
  id: string;
  claim_ids: string[];
  evidence_ids: string[];
  contradiction_type: 'methodology' | 'dataset' | 'population' | 'time_period' | 'definitions' | 'assumptions' | 'units' | 'conditions' | 'genuine_disagreement';
  explanation: string;
  resolution_status: 'unresolved' | 'explained' | 'resolved';
}

export interface BudgetStatus {
  model_calls: number;
  max_model_calls: number;
  input_tokens: number;
  max_input_tokens: number;
  output_tokens: number;
  max_output_tokens: number;
  tool_calls: number;
  max_tool_calls: number;
  sources_found: number;
  max_sources: number;
  execution_time_seconds: number;
  max_execution_time_seconds: number;
  estimated_cost_usd: number;
  warnings: string[];
}

// User type for frontend
export interface User {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
  updated_at: string;
}

export interface TaskRecord {
  task_id: string;
  agent_type: string;
  name: string;
  status: 'pending' | 'in_progress' | 'completed' | 'failed';
  subquestion_ids: string[];
  dependencies: string[];
  started_at?: string;
  completed_at?: string;
  error?: string;
  result?: Record<string, unknown>;
}

export interface AgentStatus {
  agent_type: string;
  status: 'idle' | 'running' | 'completed' | 'failed';
  current_task?: string;
  tasks_completed: number;
  tasks_total: number;
}