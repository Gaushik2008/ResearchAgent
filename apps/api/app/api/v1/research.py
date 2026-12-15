from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.api.v1.auth import get_current_active_user
from app.models.research import ResearchRun, ResearchStatus
from app.models.user import User
from app.workers.research_tasks import start_research_task

logger = get_logger(__name__)

router = APIRouter()


class ResearchRequest(BaseModel):
    question: str = Field(..., min_length=10, max_length=2000, description="The research question")
    mode: str = Field(default="standard", pattern="^(quick|standard|deep)$")
    max_sources: Optional[int] = Field(default=None, ge=1, le=100)
    max_time_seconds: Optional[int] = Field(default=None, ge=60, le=7200)


class ResearchRunResponse(BaseModel):
    id: UUID
    question: str
    mode: str
    status: str
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    progress: float = 0.0
    current_stage: Optional[str] = None

    class Config:
        from_attributes = True


class ResearchRunDetail(ResearchRunResponse):
    plan: Optional[dict] = None
    budget_usage: Optional[dict] = None
    error: Optional[str] = None


class ResearchListResponse(BaseModel):
    runs: list[ResearchRunResponse]
    total: int
    page: int
    page_size: int


@router.post("/research", response_model=ResearchRunResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_research(
    request: ResearchRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    run = ResearchRun(
        id=uuid4(),
        user_id=current_user.id,
        question=request.question,
        mode=request.mode,
        status=ResearchStatus.CREATED,
        config={
            "max_sources": request.max_sources or settings.MAX_SOURCES,
            "max_time_seconds": request.max_time_seconds or settings.MAX_EXECUTION_TIME_SECONDS,
        },
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    logger.info("research_created", run_id=str(run.id), user_id=current_user.id, mode=request.mode)

    # Start the research task asynchronously
    start_research_task.delay(str(run.id))

    return run


@router.get("/research", response_model=ResearchListResponse)
async def list_research(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(ResearchRun).where(ResearchRun.user_id == current_user.id)

    if status_filter:
        try:
            status_enum = ResearchStatus(status_filter)
            query = query.where(ResearchRun.status == status_enum)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid status filter")

    query = query.order_by(desc(ResearchRun.created_at))

    # Get total count
    count_query = select(ResearchRun).where(ResearchRun.user_id == current_user.id)
    if status_filter:
        count_query = count_query.where(ResearchRun.status == status_enum)
    total_result = await db.execute(count_query)
    total = len(total_result.scalars().all())

    # Apply pagination
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    runs = result.scalars().all()

    return ResearchListResponse(
        runs=[ResearchRunResponse.model_validate(r) for r in runs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/research/{run_id}", response_model=ResearchRunDetail)
async def get_research(
    run_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ResearchRun)
        .options(selectinload(ResearchRun.plan))
        .where(ResearchRun.id == run_id, ResearchRun.user_id == current_user.id)
    )
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    return ResearchRunDetail.model_validate(run)


@router.post("/research/{run_id}/cancel", response_model=ResearchRunResponse)
async def cancel_research(
    run_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == run_id, ResearchRun.user_id == current_user.id)
    )
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    if run.status not in [ResearchStatus.CREATED, ResearchStatus.PLANNING, ResearchStatus.RESEARCHING]:
        raise HTTPException(status_code=400, detail=f"Cannot cancel research in status: {run.status}")

    run.status = ResearchStatus.CANCELLED
    run.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(run)

    logger.info("research_cancelled", run_id=str(run.id))
    return ResearchRunResponse.model_validate(run)


@router.post("/research/{run_id}/resume", response_model=ResearchRunResponse)
async def resume_research(
    run_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == run_id, ResearchRun.user_id == current_user.id)
    )
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    if run.status not in [ResearchStatus.FAILED, ResearchStatus.INTERRUPTED, ResearchStatus.BUDGET_EXHAUSTED]:
        raise HTTPException(status_code=400, detail=f"Cannot resume research in status: {run.status}")

    run.status = ResearchStatus.CREATED
    run.error = None
    await db.commit()
    await db.refresh(run)

    start_research_task.delay(str(run.id))

    logger.info("research_resumed", run_id=str(run.id))
    return ResearchRunResponse.model_validate(run)


@router.get("/research/{run_id}/events")
async def stream_research_events(
    run_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    last_event_id: Optional[str] = Query(None),
):
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == run_id, ResearchRun.user_id == current_user.id)
    )
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    async def event_generator():
        # This is a placeholder - real implementation would stream from Redis/event store
        yield f"data: {{\"type\": \"connected\", \"run_id\": \"{run_id}\"}}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/research/{run_id}/report")
async def get_research_report(
    run_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == run_id, ResearchRun.user_id == current_user.id)
    )
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    if run.status != ResearchStatus.COMPLETED:
        raise HTTPException(status_code=400, detail="Research not completed")

    if not run.report:
        raise HTTPException(status_code=404, detail="Report not available")

    return run.report


@router.get("/research/{run_id}/export/{format}")
async def export_research(
    run_id: UUID,
    format: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ResearchRun).where(ResearchRun.id == run_id, ResearchRun.user_id == current_user.id)
    )
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail="Research run not found")

    if run.status != ResearchStatus.COMPLETED:
        raise HTTPException(status_code=400, detail="Research not completed")

    if not run.report:
        raise HTTPException(status_code=404, detail="Report not available")

    if format not in ["markdown", "json", "pdf"]:
        raise HTTPException(status_code=400, detail="Invalid format")

    # Return the report in requested format
    # Real implementation would generate the export
    return {"format": format, "content": run.report}