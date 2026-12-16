# ResearchAgent 10/10 Quality Action Plan

**Current State**: Phase 3 Milestones A-D complete (core orchestration, checkpoints, Celery, budgets). Backend quality gates pass. Frontend is minimal. Docs are empty. No benchmarks.

**Target**: 100/100 across 15 weighted categories.

---

## Category Analysis & Gap Assessment

| Category | Max | Current | Gap | Priority |
|---|---:|---:|---:|:---|
| Functional completeness | 8 | 4 | 4 | 🔴 Critical |
| AI intelligence and reasoning | 10 | 3 | 7 | 🔴 Critical |
| Multi-agent orchestration | 8 | 5 | 3 | 🟠 High |
| Research quality | 10 | 2 | 8 | 🔴 Critical |
| Evidence and citation integrity | 10 | 3 | 7 | 🔴 Critical |
| Innovation and differentiation | 7 | 1 | 6 | 🟠 High |
| Software architecture | 6 | 5 | 1 | 🟢 Medium |
| Backend and API quality | 5 | 4 | 1 | 🟢 Medium |
| Frontend design and UX | 8 | 1 | 7 | 🔴 Critical |
| Performance and efficiency | 5 | 2 | 3 | 🟠 High |
| Security and privacy | 7 | 4 | 3 | 🟠 High |
| Reliability and recovery | 5 | 3 | 2 | 🟠 High |
| Automated testing | 5 | 1 | 4 | 🔴 Critical |
| Documentation and DX | 3 | 0 | 3 | 🟠 High |
| Deployment and ops readiness | 3 | 1 | 2 | 🟠 High |
| **Total** | **100** | **39** | **61** | |

---

## Phase 1: Critical Frontend & Research Intelligence (Weeks 1-3)

### 1.1 Frontend: Live Research Command Center (Functional Completeness + Frontend UX)
**Files to create**: `apps/web/app/research/[runId]/page.tsx`, agent visualization, evidence inspector, report viewer
- Research submission page with mode selection
- Live workspace: stage, agents, tasks, sources, evidence, contradictions, budget, elapsed time
- Agent collaboration visualization (9-agent DAG with live status)
- Evidence inspector: source metadata, excerpts, claim links, verification status
- Report viewer: TOC, interactive citations, evidence inspection, export (PDF/MD/HTML)
- SSE reconnection, loading/empty/error states, keyboard nav, contrast

### 1.2 Planner Intelligence (AI Intelligence)
**Files to enhance**: `apps/api/app/agents/planner.py`
- Research intent classification (medical, technical, economic, historical, software, etc.)
- Complexity estimation → task count, depth, source types
- Ambiguity detection → clarifying questions
- Scope identification → temporal, geographic, domain
- Source strategy selection per question type
- Primary vs secondary source routing
- Academic vs web routing
- Dependency-aware planning with dynamic prioritization

### 1.3 Adaptive Supervisor (AI Intelligence + Orchestration)
**Files to enhance**: `apps/api/app/workflows/supervisor.py`, `apps/api/app/agents/supervisor.py`
- Unanswered subquestion detection
- Weak evidence identification
- Missing primary sources detection
- Contradictory findings analysis
- Outdated information flagging
- Unreliable source detection
- Source diversity assessment
- Unsupported numerical claims detection
- Diminishing returns stopping conditions
- Intelligent continue/refine/change/verify/reuse/revise/finalize decisions

---

## Phase 2: Research Quality & Evidence Integrity (Weeks 3-5)

### 2.1 Source Discovery Excellence (Research Quality)
**Files to enhance**: `apps/api/app/agents/web_researcher.py`, `academic_researcher.py`, `data_researcher.py`
- Source type prioritization per question (primary > secondary > tertiary)
- Official docs, gov publications, primary datasets, standards orgs, systematic reviews
- Domain credibility without auto-trust
- Primary/secondary source distinction preserved

### 2.2 Transparent Source Assessment (Evidence Integrity)
**Files to enhance**: `apps/api/app/agents/source_verifier.py`
- Explainable assessment: type, authorship, publisher, date, methodology, evidence availability, relevance, independence, retrieval completeness, publication status, limitations
- Exposed assessment reasons to user
- No arbitrary credibility percentages

### 2.3 Claim-Level Evidence Grounding (Evidence Integrity)
**Files to enhance**: `apps/api/app/agents/evidence_analyst.py`, `critic.py`
- Claim IDs, supporting/opposing evidence IDs
- Exact source excerpts with locations
- Publication metadata, verification states
- Support assessments, uncertainty classifications
- Citation → evidence inspection UI

### 2.4 Citation Integrity Enforcement (Evidence Integrity)
**Files to enhance**: `apps/api/app/agents/critic.py`, `report_writer.py`
- Zero fabricated URLs in accepted reports
- Zero nonexistent citation IDs
- Zero fabricated quotations
- Zero cross-tenant evidence references
- Deterministic citation validation
- Semantic verification separate from structural

### 2.5 Temporal Intelligence (Research Quality)
**Files to enhance**: All researchers, `evidence_analyst.py`
- Publication date, last updated, retrieval date, observation period, version, cutoff date
- Current vs historical vs outdated vs undated distinction
- Time-sensitive prioritization without discarding foundational sources

### 2.6 Quantitative Research Excellence (Research Quality)
**Files to enhance**: `apps/api/app/tools/evidence.py`, `data_researcher.py`
- Preserve: values, units, denominators, sample sizes, populations, periods, methods, uncertainty
- Deterministic: percentages, changes, ratios, differences, unit conversions, weighted calcs, descriptive stats
- Reject incompatible comparisons
- Charts/tables only from extracted data

---

## Phase 3: Innovation & Differentiation (Weeks 5-7)

### 3.1 Evidence Intelligence Graph (Innovation)
**Files to create**: `apps/api/app/workflows/evidence_graph.py`, frontend graph viz
- Research Question → Subquestion → Source → Evidence → Claim → Finding → Report Section
- Supporting/contradicting/related relationships
- Source independence, verification status, evidence gaps
- Interactive relationship explorer

### 3.2 Research Coverage Map (Innovation)
**Files to create**: `apps/api/app/workflows/coverage.py`, frontend coverage view
- Per subquestion: status, agents, sources, evidence, contradictions, unanswered, limitations
- Measurable coverage criteria (not fabricated percentages)

### 3.3 Contradiction Intelligence Engine (Innovation)
**Files to enhance**: `apps/api/app/agents/evidence_analyst.py`
- Classify contradiction sources: methodology, dataset, population, time, definitions, assumptions, units, conditions, genuine disagreement
- Preserve both sides
- Generate understandable explanations
- Identify unresolved contradictions

### 3.4 Evidence Gap-Driven Self-Improvement (Innovation)
**Files to enhance**: `apps/api/app/workflows/research_graph_v2.py`, `supervisor.py`
- Research → Verify → Identify Gaps → Plan Targeted Research → Retrieve → Re-evaluate → Finalize
- Preserve validated evidence, avoid duplicates, respect budgets/revision limits
- Stop when impractical, record corrective actions

### 3.5 Research Reproducibility Manifest (Innovation)
**Files to create**: `apps/api/app/workflows/manifest.py`, export endpoint
- Question, mode, plan, queries, providers, models, prompts, sources, timestamps, evidence, evaluation, budget, usage, report version, limitations
- Deterministic replay for controlled fixtures

---

## Phase 4: Premium Product Experience (Weeks 7-9)

### 4.1 Product Identity & Landing Page (Frontend UX)
**Files to create**: `apps/web/app/page.tsx` (redesign), design system
- Consistent name, visual identity, typography, color, spacing, components, icons
- Landing: what it does, why different, how agents collaborate, evidence grounding, how to start
- Meaningful examples, immediate research action

### 4.2 Agent Collaboration Visualization (Frontend UX)
**Files to create**: `apps/web/components/agent-viz.tsx`
- Agent roles, task deps, active execution, completed/failed handoffs, research branches, verification stages, revision loops
- Actual persisted events, reduced-motion support

### 4.3 Evidence Inspector & Report Workspace (Frontend UX)
**Files to create**: `apps/web/components/evidence-inspector.tsx`, `report-workspace.tsx`
- Source title, URL, author, publisher, dates, type, excerpt, location, claims, verification, assessment, limitations
- Filtering, search, source vs AI distinction
- Report: typography, TOC, interactive citations, methodology, evaluation, export, status, limitations

### 4.4 UX Quality Gates (Frontend UX)
- Every button/nav/form/export/filter works
- Readable errors, appropriate loading/empty states
- Auth failures handled, reload preserves access, SSE reconnection
- Mobile usable, keyboard nav, focus visible, contrast adequate

---

## Phase 5: Architecture, Reliability & Testing (Weeks 9-11)

### 5.1 Architecture Quality (Architecture)
**Files to review/refactor**: All workflow/agent files
- Clear separation, explicit boundaries, typed interfaces, validated contracts
- Minimal coupling, predictable deps, consistent errors, reliable cleanup
- Explicit workflow authority, secure defaults

### 5.2 Production Reliability (Reliability)
**Files to enhance**: `apps/api/app/workers/research_tasks.py`, `celery_app.py`
- Durable dispatch, transactional persistence, safe worker ownership
- Stale worker protection, idempotent ops, duplicate handling
- Durable checkpoints, interruption recovery, cancellation, eligible resume
- Partial failure, deadline enforcement, provider outage handling
- Browser reconnection

### 5.3 Operational Excellence (Ops Readiness)
**Files to create**: `apps/api/app/api/v1/health.py` (enhanced), `ops/`
- API/DB/Redis/worker/queue/provider health
- Queue backlog, provider config/availability
- Research failures, resource exhaustion, checkpoint recovery
- Meaningful logs, correlation IDs, no secret exposure

### 5.4 Comprehensive Testing (Testing)
**Files to create**: `apps/api/tests/integration/`, `tests/e2e/`, `tests/benchmark/`
- Unit tests for all agents/tools/workflows
- Integration tests for API endpoints
- E2E tests for critical user flows
- Security tests for adversarial scenarios
- Benchmark suite: 30+ evaluation cases (factual, academic, technical, quantitative, historical, time-sensitive, multi-source, contradictory, ambiguous, insufficient, inaccessible, malicious, invalid, budget exhaustion)
- Deterministic fixtures with explicit outcomes

---

## Phase 6: Performance & Security (Weeks 11-13)

### 6.1 Performance Optimization (Performance)
- Target: Quick ≤120s, Standard ≤300s, Deep ≤600s
- API p95 <500ms, SSE delivery <2s, CWV good thresholds
- Actual concurrent task execution
- Model request counts, prompt size, redundant invocations
- Duplicate evidence extraction, repeated report generation
- Strong-model usage, excessive retries, structured-output repairs
- Search/query duplication, source retrieval duplication, cache effectiveness

### 6.2 Security Hardening (Security)
- Auth, authorization, tenant isolation, secret protection
- SSRF prevention, DNS rebinding mitigation, prompt injection resistance
- Safe HTML/Markdown/PDF handling, request limits, resource budgets
- Workflow permissions, worker ownership, checkpoint integrity
- Dependency security, adversarial tests
- User research isolation, deletion, retention, secret redaction
- Safe logging, minimal data collection, cross-run reuse handling

---

## Phase 7: Benchmarking & Competitive Analysis (Weeks 13-15)

### 7.1 Research Quality Benchmark (Testing + Research Quality)
- 30+ carefully designed evaluation cases
- Metrics: citation integrity, quotation validity, claim support, unsupported rate, coverage, relevance, diversity, contradiction detection, numerical accuracy, uncertainty communication, completeness, success rate, resource efficiency
- Deterministic vs human-labeled vs model-assisted vs estimated vs subjective classification

### 7.2 Competitive Benchmarking (Innovation)
- Compare: ChatGPT Deep Research, Perplexity, Gemini Deep Research, Elicit, Consensus
- Differentiators: inspectable claim-evidence, gap-driven research, contradiction analysis, durable recovery, atomic budgets, reproducible manifests, transparent orchestration
- Document strengths/limitations honestly

### 7.3 Baseline Comparison (Testing)
- Single-agent pipeline comparison
- Same questions, sources, models, budgets, criteria
- Citation integrity, evidence coverage, claim support, contradiction detection, report quality, model calls, tokens, duration
- Document where simpler approach wins

---

## Phase 8: Capstone & Portfolio Readiness (Weeks 15-17)

### 8.1 Documentation (Documentation)
**Files to create**: `docs/` all directories, `README.md`, `ARCHITECTURE.md`, `API.md`, `DEPLOYMENT.md`, `SECURITY.md`, `BENCHMARKS.md`, `LIMITATIONS.md`
- Clear repo description, topics, high-quality README
- Actual screenshots, architecture diagrams, feature docs
- Quick-start, env config, test instructions, benchmark results
- Security docs, known limitations, release notes, license
- Verified CI status, no fake badges

### 8.2 Demo Preparation (Portfolio)
- 3-5 min polished demo: submission → planning → parallel execution → source discovery → evidence → verification → contradiction → report → evaluation → interactive citations → export
- Prerecorded fallback, clearly labeled

### 8.3 Technical Interview Readiness (Documentation)
- Concise explanations for all 13 topics in directive section 50
- Reflect actual implementation

### 8.4 Final Quality Report (Quality Ledger)
**File to create**: `docs/QUALITY_AUDIT.md`
- Baseline → final scores per category
- Evidence, acceptance criteria, implementation, tests, benchmarks
- Defects discovered/resolved, remaining deductions
- Verification limitations
- Overall score, functional/live/security/performance/research/competitive/capstone/portfolio/deployment summaries

---

## Execution Order & Dependencies

```
Phase 1 (Frontend + Planner + Supervisor) 
    → Phase 2 (Source Discovery + Evidence Integrity) 
        → Phase 3 (Innovation Features)
            → Phase 4 (Polish UX)
                → Phase 5 (Architecture + Reliability + Testing)
                    → Phase 6 (Performance + Security)
                        → Phase 7 (Benchmarks + Competitive)
                            → Phase 8 (Docs + Demo + Final Report)
```

**Parallel tracks where possible**:
- Frontend development (Phases 1, 4) can run parallel to backend intelligence (Phases 1, 2, 3)
- Testing infrastructure (Phase 5) can start early
- Documentation (Phase 8) continuous throughout

---

## Risk Mitigation

| Risk | Mitigation |
|---|---|
| External provider latency affects benchmarks | Use deterministic fixtures for regression; smaller live benchmark when quota permits |
| Docker/DB not available for integration testing | Use TestClient with mocked DB; document as limitation |
| Scope creep from 55-section directive | Strict prioritization per rubric weights; defer non-blocking items |
| Frontend complexity | Start with core command center; add evidence graph/coverage map as enhancements |
| Security audit scope | Focus on critical/high severity; document residual risks |

---

## Success Criteria (Evidence-Based)

- [ ] Full-stack research run executes and produces report with citations
- [ ] 9 agents demonstrate parallel execution with validated handoffs
- [ ] Citation referential integrity 100% on fixtures
- [ ] Zero fabricated sources in accepted benchmark reports
- [ ] Worker interruption recovery verified
- [ ] Tenant isolation verified
- [ ] Budget enforcement verified under concurrency
- [ ] Frontend command center reflects actual backend state
- [ ] All 15 rubric categories have measurable evidence
- [ ] QUALITY_AUDIT.md documents every score with evidence