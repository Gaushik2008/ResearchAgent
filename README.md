# ResearchForge AI

**Autonomous Multi-Agent Research Platform**

ResearchForge AI is a production-oriented autonomous multi-agent AI research platform that accepts natural-language research questions and produces professionally structured, evidence-grounded research reports with full citation tracking.

[![CI](https://github.com/Gaushik2008/ResearchAgent/workflows/CI/badge.svg)](https://github.com/Gaushik2008/ResearchAgent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Node 22+](https://img.shields.io/badge/node-22+-green.svg)](https://nodejs.org/)

## Internal pilot

Use this application for analyst-led research on public information. Start with
a vendor comparison, engineering pilot, market assessment or build-or-buy brief
in New Research. Edit the question to specify the decision, alternatives,
time period and acceptance criteria. Questions and source material may go
to external providers. Keep private company and customer information out.

Production Compose closes self-registration by default. Keep the network
restriction in place. After migrations and startup, provision one account
per analyst from a trusted terminal on the host, using the same Compose
environment file as the running stack.

```bash
docker compose -f compose.prod.yml exec api python -m app.provision
```

Enter the email and password interactively. Existing accounts can still sign in.
Review existing users before rollout. Development permits self-registration
by default. Set ALLOW_SELF_REGISTRATION=false to close it there too.

For an initial trial, have two analysts independently check a vendor decision.
Open the primary sources for each material claim, record publication dates,
check conflicting findings and mark missing evidence. Have a named reviewer
approve any recommendation outside the app. A completed run is not approval.
Track unsupported claims, elapsed time, cost per report and reviewer corrections.
Stop the trial if data crosses accounts or a material citation cannot be traced.

Accounts own separate runs. Shared workspaces, company SSO, approval records,
enforced retention and live-provider acceptance are outside this pilot.
Resolve dependency audit findings before rollout.

## Features

- **Nine Specialized Agents**: Supervisor, Planner, Web Researcher, Academic Researcher, Data Researcher, Source Verifier, Evidence Analyst, Report Writer, and Critic
- **Real Source Retrieval**: Web search (Tavily/Brave), academic papers (arXiv/OpenAlex/Crossref), and data sources
- **Evidence-Grounded Reports**: Reports include source references for human verification
- **Contradiction Detection**: Identifies and presents conflicting findings transparently
- **Live Execution Tracking**: Watch agents work in real-time via Server-Sent Events
- **Quality Gates**: Deterministic validation + model-assisted evaluation with bounded self-correction
- **Access controls**: Prompt injection defense, SSRF protection, owner-scoped research runs
- **Three Research Modes**: Quick, Standard, and Deep research with configurable depth

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      ResearchForge AI                           │
├─────────────────────────────────────────────────────────────────┤
│  Frontend (Next.js 14 + React 18 + Tailwind)                   │
│  ├── Landing Page                                               │
│  ├── Research Workspace                                         │
│  ├── Live Execution Timeline                                    │
│  ├── Evidence Explorer                                          │
│  ├── Report Viewer (MD/PDF/JSON)                                │
│  └── Run History                                                │
├─────────────────────────────────────────────────────────────────┤
│  Backend (FastAPI + Python 3.12)                                │
│  ├── REST API v1                                                │
│  ├── LangGraph Workflow Orchestration                           │
│  ├── Agent Runtime (9 agents)                                   │
│  ├── Tool Registry                                              │
│  └── Evidence/Citation Engine                                   │
├─────────────────────────────────────────────────────────────────┤
│  Workers (Celery + Redis)                                       │
│  ├── Research Task Execution                                    │
│  ├── Checkpoint Persistence                                     │
│  └── Budget Enforcement                                         │
├─────────────────────────────────────────────────────────────────┤
│  Data Layer                                                     │
│  ├── PostgreSQL + pgvector (Primary)                            │
│  └── Redis (Cache + Queue + Events)                             │
└─────────────────────────────────────────────────────────────────┘
```

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Node.js 22+ (for local frontend development)
- Python 3.12+ (for local backend development)
- NVIDIA NIM API key (or other OpenAI-compatible provider)
- Tavily or Brave Search API key

### Using Docker Compose (Recommended)

```bash
# Clone the repository
git clone https://github.com/Gaushik2008/ResearchAgent.git
cd ResearchAgent

# Copy environment template and configure
cp .env.example .env
# Edit .env with your API keys

# Start all services
docker compose up --build

# Access the application
# Frontend: http://localhost:3000
# API Docs: http://localhost:8000/docs
```

### Local Development

#### Backend

```bash
cd apps/api

# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e .[dev]

# Set up environment
cp ../../.env.example .env
# Edit .env

# Run database migrations
alembic upgrade head

# Start API server
uvicorn app.main:app --reload

# Start worker (in separate terminal)
celery -A app.workers.celery_app worker --loglevel=INFO
```

#### Frontend

```bash
cd apps/web

# Install dependencies
npm install

# Start development server
npm run dev
```

## Configuration

Key environment variables (see `.env.example` for full list):

| Variable | Description | Required |
|----------|-------------|----------|
| `MODEL_PROVIDER_API_KEY` | NVIDIA NIM or OpenAI-compatible API key | Yes |
| `TAVILY_API_KEY` / `BRAVE_SEARCH_API_KEY` | Web search API key | Yes |
| `DATABASE_URL` | PostgreSQL connection string | Yes |
| `REDIS_URL` | Redis connection string | Yes |
| `SECRET_KEY` | JWT signing key (32+ chars) | Yes |
| `MAX_MODEL_CALLS` | Budget limit per research run | No (default: 100) |
| `MAX_SOURCES` | Maximum sources per run | No (default: 30) |

## Research Modes

| Mode | Subquestions | Tasks | Sources | Time | Best For |
|------|--------------|-------|---------|------|----------|
| **Quick** | 3-5 | 5-10 | ≤10 | ~2 min | Quick fact-checking |
| **Standard** | 5-8 | 10-20 | ≤30 | ~10 min | General research |
| **Deep** | 8-15 | 20-40 | ≤50 | ~30 min | Comprehensive analysis |

## API Usage

### Start Research

```bash
curl -X POST http://localhost:8000/api/v1/research \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What are the current capabilities of autonomous AI coding agents?",
    "mode": "standard"
  }'
```

### Check Progress (SSE)

```bash
curl -N -H "Authorization: Bearer YOUR_TOKEN" \
  http://localhost:8000/api/v1/research/{run_id}/events
```

### Get Report

```bash
curl -H "Authorization: Bearer YOUR_TOKEN" \
  http://localhost:8000/api/v1/research/{run_id}/report
```

### Export Report

```bash
# Markdown
curl -H "Authorization: Bearer YOUR_TOKEN" \
  http://localhost:8000/api/v1/research/{run_id}/export/markdown

# PDF
curl -H "Authorization: Bearer YOUR_TOKEN" \
  http://localhost:8000/api/v1/research/{run_id}/export/pdf

# JSON
curl -H "Authorization: Bearer YOUR_TOKEN" \
  http://localhost:8000/api/v1/research/{run_id}/export/json
```

## Project Structure

```
ResearchAgent/
├── apps/
│   ├── web/                 # Next.js frontend
│   │   ├── app/             # App Router pages
│   │   ├── components/      # React components
│   │   ├── hooks/           # Custom hooks
│   │   ├── lib/             # Utilities
│   │   └── types/           # TypeScript types
│   └── api/                 # FastAPI backend
│       ├── app/
│       │   ├── api/         # API routes
│       │   ├── agents/      # Agent implementations
│       │   ├── core/        # Config, DB, logging
│       │   ├── models/      # SQLAlchemy models
│       │   ├── workflows/   # LangGraph workflows
│       │   └── workers/     # Celery tasks
│       ├── alembic/         # Database migrations
│       └── tests/           # Backend tests
├── packages/
│   └── contracts/           # Shared TypeScript/Python types
├── infrastructure/
│   └── docker/              # Dockerfiles
├── docs/                    # Documentation
├── .github/workflows/       # CI/CD
├── docker-compose.yml
└── .env.example
```

## Testing

```bash
# Backend tests
cd apps/api
pytest -v

# Frontend tests
cd apps/web
npm run test

# E2E tests
npm run test:e2e
```

## Deployment

### Frontend (Vercel)

1. Connect repository to Vercel
2. Configure environment variables
3. Deploy automatically on push to main

### Backend (Container)

```bash
# Build production images
docker build -f infrastructure/docker/api.Dockerfile -t research-agent-api .
docker build -f infrastructure/docker/worker.Dockerfile -t research-agent-worker .

# Deploy to your container platform (AWS ECS, GCP Cloud Run, etc.)
```

### Database

Use managed PostgreSQL (AWS RDS, GCP Cloud SQL, Supabase, Neon) with pgvector extension.

### Redis

Use managed Redis (AWS ElastiCache, GCP Memorystore, Upstash).

## Security

- All external content treated as untrusted data
- URL validation and SSRF protection
- Prompt injection defenses
- JWT-based authentication
- Tenant isolation at database level
- Secret redaction in logs
- Rate limiting on API endpoints

## Limitations

- Requires external API keys for model provider and search services
- PDF extraction quality varies by document complexity
- Real-time collaboration not yet implemented
- Limited to English-language sources currently

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make changes with tests
4. Run CI checks locally
5. Submit a pull request

## License

MIT License - see [LICENSE](LICENSE) for details.

## Acknowledgments

- Built for the Homingo Multi-Agent Systems Capstone
- Inspired by research on autonomous AI agents
- Uses LangGraph for workflow orchestration
- Model inference via NVIDIA NIM

## Links

- **Repository**: https://github.com/Gaushik2008/ResearchAgent
- **Issues**: https://github.com/Gaushik2008/ResearchAgent/issues
- **Discussions**: https://github.com/Gaushik2008/ResearchAgent/discussions