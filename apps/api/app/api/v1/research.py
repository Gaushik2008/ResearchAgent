from collections.abc import AsyncGenerator
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.auth import get_current_active_user
from app.core.database import get_db
from app.core.logging import get_logger
from app.models.research import ResearchRun, ResearchStatus
from app.models.user import User
from app.workers.research_tasks import start_research_task

logger = get_logger(__name__)

router = APIRouter()


class ResearchCreate(BaseModel):
    question: str = Field(..., min_length=1, max_length=5000)
    mode: str = Field(default="standard", pattern="^(quick|standard|deep)$")
    config: dict = Field(default_factory=dict)


class ResearchResponse(BaseModel):
    id: str
    question: str
    mode: str
    status: str
    progress: float
    current_stage: str
    config: dict
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class ResearchDetailResponse(ResearchResponse):
    report: dict | None = None
    evaluation: dict | None = None
    error: str | None = None


# --- New Response Models for Innovation Features (Sections 15-19) ---

class EvidenceGraphResponse(BaseModel):
    nodes: dict[str, dict] = Field(default_factory=dict)
    edges: list[dict] = Field(default_factory=list)


class SubquestionCoverageResponse(BaseModel):
    subquestion_id: str
    question: str
    status: str
    assigned_agents: list[str] = Field(default_factory=list)
    sources_collected: int = 0
    supporting_evidence_count: int = 0
    contradicting_evidence_count: int = 0
    unanswered_aspects: list[str] = Field(default_factory=list)
    coverage_score: float = 0.0
    limitations: list[str] = Field(default_factory=list)


class ResearchCoverageResponse(BaseModel):
    subquestions: list[SubquestionCoverageResponse] = Field(default_factory=list)
    overall_coverage: float = 0.0
    evidence_gaps: list[str] = Field(default_factory=list)
    unanswered_questions: list[str] = Field(default_factory=list)


class ContradictionAnalysisResponse(BaseModel):
    contradiction_id: str
    description: str
    claim_ids: list[str]
    evidence_ids: list[str]
    severity: str
    contradiction_type: str
    explanation: str
    resolution: str | None = None
    unresolved_reason: str | None = None


class ContradictionEngineResponse(BaseModel):
    contradictions: list[ContradictionAnalysisResponse] = Field(default_factory=list)


class ReproducibilityManifestResponse(BaseModel):
    run_id: str
    question: str
    mode: str
    plan: dict | None = None
    search_queries: list[str] = Field(default_factory=list)
    model_identifier: str
    prompt_versions: dict = Field(default_factory=dict)
    source_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    evaluation_criteria: dict = Field(default_factory=dict)
    budget_config: dict = Field(default_factory=dict)
    actual_resource_usage: dict = Field(default_factory=dict)
    report_version: int = 0
    known_limitations: list[str] = Field(default_factory=list)
    generated_at: str


async def stream_research_events(run_id: str, db: AsyncSession) -> AsyncGenerator[str, None]:
    """Stream research events via SSE."""
    # This would be implemented with a proper event store
    # For now, we'll poll the database
    import asyncio
    import json

    last_progress = -1.0
    while True:
        result = await db.execute(
            select(ResearchRun).where(ResearchRun.id == UUID(run_id))
        )
        run = result.scalar_one_or_none()
        if not run:
            yield f"data: {json.dumps({'error': 'Run not found'})}\n\n"
            break

        if run.progress != last_progress:
            data = {
                "run_id": str(run.id),
                "status": run.status.value,
                "progress": run.progress,
                "stage": run.current_stage,
                "updated_at": run.updated_at.isoformat() if run.updated_at else None,
            }
            yield f"data: {json.dumps(data)}\n\n"
            last_progress = run.progress

        if run.status in (ResearchStatus.COMPLETED, ResearchStatus.FAILED):
            break

        await asyncio.sleep(1)


@router.post("", response_model=ResearchResponse, status_code=status.HTTP_201_CREATED)
async def create_research(
    research: ResearchCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> ResearchResponse:
    run = ResearchRun(
        owner_id=current_user.id,
        question=research.question,
        mode=research.mode,
        config=research.config,
        status=ResearchStatus.CREATED,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    # Start background task
    start_research_task.delay(str(run.id))

    return ResearchResponse(
        id=str(run.id),
        question=run.question,
        mode=run.mode,
        status=run.status.value,
        progress=run.progress,
        current_stage=run.current_stage,
        config=run.config,
        created_at=run.created_at,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


@router.get("", response_model=list[ResearchResponse])
async def list_research(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[ResearchResponse]:
    query = select(ResearchRun).where(ResearchRun.owner_id == current_user.id).order_by(desc(ResearchRun.created_at))
    if status:
        query = query.where(ResearchRun.status == ResearchStatus(status))

    result = await db.execute(query.offset(skip).limit(limit))
    runs = result.scalars().all()

    return [
        ResearchResponse(
            id=str(r.id),
            question=r.question,
            mode=r.mode,
            status=r.status.value,
            progress=r.progress,
            current_stage=r.current_stage,
            config=r.config,
            created_at=r.created_at,
            started_at=r.started_at,
            completed_at=r.completed_at,
        )
        for r in runs
    ]


@router.get("/{run_id}", response_model=ResearchDetailResponse)
async def get_research(
    run_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> ResearchDetailResponse:
    result = await db.execute(
        select(ResearchRun)
        .where(ResearchRun.id == UUID(run_id))
        .where(ResearchRun.owner_id == current_user.id)
        .options(selectinload(ResearchRun.tasks))
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    return ResearchDetailResponse(
        id=str(run.id),
        question=run.question,
        mode=run.mode,
        status=run.status.value,
        progress=run.progress,
        current_stage=run.current_stage,
        config=run.config,
        created_at=run.created_at,
        started_at=run.started_at,
        completed_at=run.completed_at,
        report=run.source_metadata.get("report"),
        evaluation=run.source_metadata.get("evaluation"),
        error=run.error,
    )


@router.get("/{run_id}/stream")
async def stream_research(
    run_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    # Verify ownership
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == UUID(run_id), ResearchRun.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Research run not found")

    return StreamingResponse(
        stream_research_events(run_id, db),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_research(
    run_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == UUID(run_id), ResearchRun.owner_id == current_user.id)
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    await db.delete(run)
    await db.commit()


# --- Innovation Feature Endpoints (Sections 15-19) ---

@router.get("/{run_id}/evidence-graph", response_model=EvidenceGraphResponse)
async def get_evidence_graph(
    run_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> EvidenceGraphResponse:
    """Get the Evidence Intelligence Graph (Section 15).

    Returns nodes (sources, evidence, claims, findings, report sections) and edges
    representing relationships: supports, contradicts, related_to, derived_from, cites.
    """
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == UUID(run_id), ResearchRun.owner_id == current_user.id)
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    evidence_graph = run.source_metadata.get("evidence_graph", {})
    return EvidenceGraphResponse(
        nodes=evidence_graph.get("nodes", {}),
        edges=evidence_graph.get("edges", []),
    )


@router.get("/{run_id}/coverage-map", response_model=ResearchCoverageResponse)
async def get_coverage_map(
    run_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> ResearchCoverageResponse:
    """Get the Research Coverage Map (Section 16).

    Returns per-subquestion coverage status, sources collected, evidence counts,
    coverage scores, identified gaps, and unanswered questions.
    """
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == UUID(run_id), ResearchRun.owner_id == current_user.id)
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    coverage_map = run.source_metadata.get("coverage_map", {})
    subquestions = []
    for sq in coverage_map.get("subquestions", []):
        subquestions.append(SubquestionCoverageResponse(**sq))

    return ResearchCoverageResponse(
        subquestions=subquestions,
        overall_coverage=coverage_map.get("overall_coverage", 0.0),
        evidence_gaps=coverage_map.get("evidence_gaps", []),
        unanswered_questions=coverage_map.get("unanswered_questions", []),
    )


@router.get("/{run_id}/contradictions", response_model=ContradictionEngineResponse)
async def get_contradictions(
    run_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> ContradictionEngineResponse:
    """Get the Contradiction Intelligence Engine analysis (Section 17).

    Returns all detected contradictions classified by type:
    methodological, dataset, population, temporal, definitional, unit, assumption, genuine.
    Includes severity, explanation, resolution, and unresolved reasons.
    """
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == UUID(run_id), ResearchRun.owner_id == current_user.id)
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    contradiction_engine = run.source_metadata.get("contradiction_engine", {})
    contradictions = []
    for c in contradiction_engine.get("contradictions", []):
        contradictions.append(ContradictionAnalysisResponse(**c))

    return ContradictionEngineResponse(contradictions=contradictions)


@router.get("/{run_id}/reproducibility-manifest", response_model=ReproducibilityManifestResponse)
async def get_reproducibility_manifest(
    run_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> ReproducibilityManifestResponse:
    """Get the Research Reproducibility Manifest (Section 19).

    Returns complete execution trace for full reproducibility:
    run_id, question, plan, search_queries, model_identifier, prompt_versions,
    source_ids, evidence_ids, claim_ids, evaluation_criteria, budget_config,
    actual_resource_usage, report_version, known_limitations.
    """
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == UUID(run_id), ResearchRun.owner_id == current_user.id)
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    manifest = run.source_metadata.get("reproducibility_manifest", {})
    return ReproducibilityManifestResponse(**manifest)
