# IMPLEMENTATION_PLAN.md — ResearchAgent Implementation Phases

This document tracks the detailed implementation plan across all phases.

## Phase 0 — Repository Initialization ✅ COMPLETED

- [x] Initialize git repository
- [x] Create monorepo directory structure
- [x] Create root package.json with workspaces
- [x] Create .gitignore
- [x] Create .env.example
- [x] Create docker-compose.yml
- [x] Create README.md
- [x] Create AGENTS.md
- [x] Set up baseline CI/CD workflow

## Phase 1 — Infrastructure and Persistence ✅ COMPLETED

- [x] FastAPI application with health endpoints
- [x] Next.js 14 App Router setup
- [x] PostgreSQL with pgvector configuration
- [x] Redis configuration
- [x] SQLAlchemy 2.0 async models
- [x] Alembic migrations (initial schema)
- [x] Docker Compose for local development
- [x] Shared contracts package structure
- [x] Structured logging with structlog
- [x] OpenTelemetry instrumentation setup

## Phase 2 — Core Agent Runtime ✅ COMPLETED (Core Structure)

- [x] BaseAgent abstract class with config
- [x] AgentConfig, AgentResult types
- [x] Supervisor agent (workflow coordination)
- [x] Planner agent (research decomposition)
- [x] LangGraph workflow structure
- [x] ResearchState definition
- [x] Workflow graph with conditional edges
- [x] Checkpoint persistence design
- [ ] Durable checkpoint implementation (LangGraph SQLite/Postgres)
- [ ] Task dependency validation
- [ ] Budget enforcement in supervisor

## Phase 3 — Research Integrations ✅ COMPLETED (Stub Implementations)

- [x] WebResearcher agent structure
- [x] AcademicResearcher agent structure
- [x] DataResearcher agent structure
- [x] Search tool interfaces
- [x] Retrieval tool interfaces
- [ ] Tavily API integration
- [ ] Brave Search API integration
- [ ] arXiv API integration
- [ ] OpenAlex API integration
- [ ] Crossref API integration
- [ ] HTML content extraction
- [ ] PDF text extraction
- [ ] Source metadata normalization
- [ ] Deduplication by content hash
- [ ] Retry handling with exponential backoff

## Phase 4 — Evidence and Verification ✅ COMPLETED (Core Structure)

- [x] SourceVerifier agent structure
- [x] EvidenceAnalyst agent structure
- [x] Evidence extraction framework
- [x] Claim generation with citations
- [x] Contradiction detection structure
- [x] Source verification logic
- [ ] Citation referential integrity checks
- [ ] DOI validation
- [ ] Provenance tracking

## Phase 5 — Report Production ✅ COMPLETED (Core Structure)

- [x] ReportWriter agent structure
- [x] ResearchReport schema
- [x] Report sections: executive summary, methodology, findings, evidence analysis, contradictions, limitations, conclusion
- [x] Reference generation
- [x] Markdown export structure
- [x] JSON export structure
- [ ] PDF export (WeasyPrint integration)
- [ ] Citation formatting consistency

## Phase 6 — Quality Evaluation ✅ COMPLETED (Core Structure)

- [x] Critic/Evaluator agent structure
- [x] Deterministic gates framework
- [x] Model-assisted evaluation dimensions
- [x] EvaluationResult schema
- [x] Revision request generation
- [ ] Bounded self-correction loop implementation
- [ ] Partial completion handling

## Phase 7 — Reliability and Observability ✅ PARTIAL

- [x] Budget tracking structure
- [x] TraceEvent model
- [x] Structured logging
- [ ] Budget enforcement before expensive ops
- [ ] Execution tracing API
- [ ] Durable event streaming (SSE)
- [ ] Cancellation propagation
- [ ] Resume from checkpoint
- [ ] Concurrent execution safeguards
- [ ] Provider failure handling with fallbacks

## Phase 8 — Frontend ✅ COMPLETED (Core Pages)

- [x] Landing page with research input
- [x] Research workspace page structure
- [x] Live execution timeline (SSE consumer)
- [x] Evidence explorer page structure
- [x] Report viewer page structure
- [x] Run history page structure
- [x] Settings page structure
- [x] shadcn/ui component library
- [x] TanStack Query integration
- [x] Theme support (dark/light)
- [ ] Real-time agent activity cards
- [ ] Task dependency graph visualization
- [ ] Source/citation linking in report
- [ ] Export controls (MD/PDF/JSON)

## Phase 9 — Security and Testing ✅ PARTIAL

- [ ] Unit tests for all agents
- [ ] Integration tests for API
- [ ] E2E tests with Playwright
- [ ] Adversarial security tests
- [ ] Prompt injection tests
- [ ] SSRF protection tests
- [ ] Dependency vulnerability scanning
- [ ] CI/CD pipeline validation

## Phase 10 — Release and Deployment ✅ PENDING

- [ ] Production Docker images
- [ ] Deployment documentation
- [ ] Vercel frontend deployment config
- [ ] Container backend deployment config
- [ ] Managed PostgreSQL/Redis setup
- [ ] Health/readiness endpoints verified
- [ ] Production smoke tests
- [ ] Final documentation review

---

## Current Sprint Focus

**Priority**: Complete Phase 3 (Research Integrations) and Phase 7 (Reliability)

### Immediate Next Steps

1. Implement Tavily/Brave Search API clients
2. Implement arXiv/OpenAlex/Crossref clients
3. Add HTML/PDF content extraction
4. Implement durable LangGraph checkpoints
5. Add budget enforcement in supervisor
6. Implement SSE event streaming
7. Add cancellation/resume logic
8. Write unit tests for all agents

### Blockers

- Need NVIDIA NIM API key for model provider
- Need Tavily/Brave Search API keys
- Need managed PostgreSQL/Redis for production deployment