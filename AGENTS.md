# AGENTS.md — Development Guidance for ResearchAgent

This document provides durable development guidance for subsequent Codex sessions working on ResearchAgent.

## Project Overview

ResearchAgent is an autonomous multi-agent AI research platform that produces evidence-grounded research reports. The system uses nine specialized agents orchestrated via LangGraph, with a FastAPI backend, Next.js frontend, PostgreSQL database, and Celery workers.

## Architecture Principles

1. **Real multi-agent execution** — Not a single LLM call pretending to be multiple agents
2. **Evidence before generation** — Research begins with actual source retrieval
3. **Reliable over impressive** — Smaller working features > elaborate fake ones
4. **Production-oriented** — Maintainable code, tests, observability, secure defaults
5. **Actual implementation** — No fake progress, hardcoded results, or non-functional exports

## Key Directories

```
apps/api/app/agents/       # Agent implementations (9 agents)
apps/api/app/workflows/    # LangGraph workflow orchestration
apps/api/app/workers/      # Celery background tasks
apps/api/app/models/       # SQLAlchemy models
apps/api/app/api/v1/       # REST API endpoints
apps/web/app/              # Next.js App Router pages
apps/web/components/       # React components (shadcn/ui based)
packages/contracts/        # Shared TypeScript/Python schemas
```

## Development Workflow

### Starting a Session

1. Check `DEVELOPMENT_STATUS.md` for current state
2. Review `IMPLEMENTATION_PLAN.md` for next phase
3. Run `docker compose up -d` to start infrastructure
4. Run backend: `cd apps/api && uvicorn app.main:app --reload`
5. Run worker: `cd apps/api && celery -A app.workers.celery_app worker --loglevel=INFO`
6. Run frontend: `cd apps/web && npm run dev`

### Making Changes

1. **Backend changes**: Edit in `apps/api/app/`, run `ruff check . && mypy app && pytest`
2. **Frontend changes**: Edit in `apps/web/`, run `npm run lint && npm run typecheck && npm run test`
3. **Database changes**: Create alembic migration: `alembic revision --autogenerate -m "description"`
4. **Shared types**: Edit in `packages/contracts/`

### Testing Requirements

- All new code must have unit tests
- Integration tests for API endpoints
- E2E tests for critical user flows
- Security tests for adversarial scenarios
- Run `pytest` and `npm run test` before committing

## Agent Development Guidelines

### Adding a New Agent

1. Create `apps/api/app/agents/new_agent.py` following the `BaseAgent` pattern
2. Define input/output Pydantic models
3. Implement `execute()` method with proper logging
4. Add to `apps/api/app/agents/__init__.py`
5. Integrate into workflow in `apps/api/app/workflows/research_graph.py`
6. Add unit tests in `apps/api/tests/agents/test_new_agent.py`

### Agent Contracts

Every agent must:
- Have distinct responsibilities
- Use explicit input/output Pydantic models
- Operate through validated contracts
- Handle failures explicitly with retries
- Emit trace events for observability
- Respect budget limits

## Database Guidelines

- Use SQLAlchemy 2.0 with async sessions
- All migrations via Alembic (no runtime table creation)
- Use UUID primary keys with `postgresql.UUID(as_uuid=True)`
- Add indexes for query patterns
- Use JSONB for flexible metadata
- Foreign keys with appropriate `ondelete` behavior

## API Guidelines

- Versioned endpoints under `/api/v1/`
- Pydantic request/response models
- Proper HTTP status codes
- Structured error responses
- Authentication via JWT Bearer tokens
- Rate limiting on all endpoints
- OpenAPI documentation auto-generated

## Frontend Guidelines

- Next.js 14 App Router with TypeScript
- Tailwind CSS + shadcn/ui components
- TanStack Query for server state
- React Hook Form + Zod for forms
- Server-Sent Events for real-time updates
- Responsive, accessible (WCAG 2.1 AA)
- Dark/light theme support

## Security Checklist

- [ ] All external content treated as untrusted data
- [ ] URL validation before retrieval (block internal IPs)
- [ ] Prompt injection defenses in agent prompts
- [ ] JWT secrets not in code
- [ ] Rate limiting on all endpoints
- [ ] CORS restricted to frontend origin
- [ ] Database queries parameterized (no raw SQL)
- [ ] File uploads validated and sandboxed
- [ ] Secrets redacted from logs

## Common Commands

```bash
# Backend
cd apps/api
ruff check .           # Lint
mypy app               # Type check
pytest                 # Test
alembic upgrade head   # Migrate DB
alembic revision --autogenerate -m "msg"  # New migration

# Frontend
cd apps/web
npm run lint           # Lint
npm run typecheck      # Type check
npm run test           # Test
npm run build          # Production build

# Docker
docker compose up --build        # Start all
docker compose down              # Stop all
docker compose logs -f api       # View logs
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| DB connection failed | Check `DATABASE_URL` in `.env`, ensure PostgreSQL running |
| Redis connection failed | Check `REDIS_URL`, ensure Redis running |
| Model API errors | Verify `MODEL_PROVIDER_API_KEY` and `MODEL_PROVIDER_BASE_URL` |
| Search not working | Verify `TAVILY_API_KEY` or `BRAVE_SEARCH_API_KEY` |
| Worker not processing | Check Celery broker/backend URLs, Redis connectivity |
| Frontend not loading | Check `NEXT_PUBLIC_API_URL`, ensure API running |

## Phase Completion Checklist

Before marking a phase complete:

- [ ] All planned files created
- [ ] Linting passes (`ruff`, `eslint`)
- [ ] Type checking passes (`mypy`, `tsc`)
- [ ] Unit tests pass (`pytest`, `vitest`)
- [ ] Integration tests pass
- [ ] Documentation updated
- [ ] `DEVELOPMENT_STATUS.md` updated
- [ ] Changes committed with descriptive message

## Contacts

- **Repository**: https://github.com/Gaushik2008/ResearchAgent
- **Owner**: Gaushik2008
- **Product**: ResearchForge AI