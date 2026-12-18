"""Celery tasks for research workflow execution with checkpoint persistence."""

import asyncio
import logging
from collections.abc import AsyncGenerator
from typing import Any
from uuid import UUID

from celery import shared_task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.models.research import ResearchCheckpoint, ResearchRun, ResearchStatus
from app.workflows.research_graph_v2 import run_research_workflow

logger = logging.getLogger(__name__)

# Create async engine for worker
worker_engine = create_async_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    poolclass=NullPool,
)

WorkerAsyncSession = async_sessionmaker(
    worker_engine, class_=AsyncSession, expire_on_commit=False
)


async def get_worker_db() -> AsyncGenerator[AsyncSession, None]:
    async with WorkerAsyncSession() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@shared_task(bind=True, max_retries=3, default_retry_delay=60, autoretry_for=(Exception,))
def start_research_task(self: Any, run_id: str) -> None:
    """Start a research workflow for the given run_id."""
    try:
        asyncio.run(_run_research_async(run_id))
    except Exception as exc:
        logger.exception(f"Research task failed for run {run_id}: {exc}")
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def resume_research_task(self: Any, run_id: str, checkpoint_id: str | None = None) -> None:
    """Resume a research workflow from a checkpoint."""
    try:
        asyncio.run(_resume_research_async(run_id, checkpoint_id))
    except Exception as exc:
        logger.exception(f"Research resume failed for run {run_id}: {exc}")
        raise self.retry(exc=exc) from exc


@shared_task
def cancel_research_task(run_id: str) -> None:
    """Cancel a running research workflow."""
    asyncio.run(_cancel_research_async(run_id))


async def _run_research_async(run_id: str) -> None:
    """Async function to run the research workflow."""
    async with WorkerAsyncSession() as db:
        # Get the research run
        result = await db.execute(select(ResearchRun).where(ResearchRun.id == UUID(run_id)))
        run = result.scalar_one_or_none()

        if not run:
            logger.error(f"Research run {run_id} not found")
            return

        if run.status not in (ResearchStatus.CREATED, ResearchStatus.FAILED, ResearchStatus.INTERRUPTED):
            logger.warning(f"Research run {run_id} not in startable status: {run.status}")
            return

        # Update status to PLANNING
        run.status = ResearchStatus.PLANNING
        run.started_at = run.started_at
        run.error = None
        await db.commit()

        logger.info(f"Starting research workflow for run {run_id}")

        try:
            # Run the research workflow
            await run_research_workflow(run_id, db)

            # Refresh and check final status
            await db.refresh(run)
            if run.status == ResearchStatus.COMPLETED:
                logger.info(f"Research workflow completed for run {run_id}")
            else:
                logger.warning(f"Research workflow ended with status {run.status} for run {run_id}")

        except Exception as e:
            logger.exception(f"Research workflow failed for run {run_id}: {e}")
            run.status = ResearchStatus.FAILED
            run.error = str(e)
            run.completed_at = run.completed_at
            await db.commit()
            raise


async def _resume_research_async(run_id: str, checkpoint_id: str | None = None) -> None:
    """Resume workflow from checkpoint."""
    from langgraph.types import RunnableConfig

    from app.workflows.research_graph_v2 import build_research_workflow

    async with WorkerAsyncSession() as db:
        result = await db.execute(select(ResearchRun).where(ResearchRun.id == UUID(run_id)))
        run = result.scalar_one_or_none()

        if not run:
            logger.error(f"Research run {run_id} not found")
            return

        # Get checkpoint
        if checkpoint_id:
            cp_result = await db.execute(
                select(ResearchCheckpoint).where(ResearchCheckpoint.id == UUID(checkpoint_id))
            )
        else:
            # Get latest checkpoint for this run
            cp_result = await db.execute(
                select(ResearchCheckpoint)
                .where(ResearchCheckpoint.run_id == UUID(run_id))
                .order_by(ResearchCheckpoint.created_at.desc())
                .limit(1)
            )

        checkpoint = cp_result.scalar_one_or_none()

        if not checkpoint:
            logger.error(f"No checkpoint found for run {run_id}")
            run.status = ResearchStatus.FAILED
            run.error = "No checkpoint found for resume"
            await db.commit()
            return

        # Restore state from checkpoint
        state_data = checkpoint.state_data

        # Update run status
        run.status = ResearchStatus.RESEARCHING  # Will be updated by workflow
        run.error = None
        await db.commit()

        logger.info(f"Resuming research workflow for run {run_id} from checkpoint {checkpoint.id}")

        try:
            workflow = build_research_workflow()
            config = RunnableConfig(
                configurable={
                    "run_id": run_id,
                    "thread_id": run_id,
                }
            )

            async for event in workflow.astream(state_data, config=config):
                await process_workflow_event(run.id, event, db)

        except Exception as e:
            logger.exception(f"Research resume failed for run {run_id}: {e}")
            run.status = ResearchStatus.FAILED
            run.error = str(e)
            run.completed_at = run.completed_at
            await db.commit()
            raise


async def _cancel_research_async(run_id: str) -> None:
    """Cancel a running research workflow."""
    async with WorkerAsyncSession() as db:
        result = await db.execute(select(ResearchRun).where(ResearchRun.id == UUID(run_id)))
        run = result.scalar_one_or_none()

        if not run:
            logger.error(f"Research run {run_id} not found")
            return

        if run.status in (ResearchStatus.COMPLETED, ResearchStatus.FAILED, ResearchStatus.CANCELLED):
            logger.info(f"Run {run_id} already in terminal state: {run.status}")
            return

        # Mark for cancellation - the workflow will check this flag
        run.config["cancellation_requested"] = True
        run.status = ResearchStatus.CANCELLED
        run.completed_at = run.completed_at
        await db.commit()

        logger.info(f"Cancelled research run {run_id}")


async def process_workflow_event(run_id: UUID, event: dict[str, Any], db: AsyncSession) -> None:
    """Process a workflow event and update the database with checkpointing."""
    from datetime import datetime, timezone
    utc = timezone.utc

    for node_name, node_state in event.items():
        if not isinstance(node_state, dict):
            continue

        # Update run with current stage and progress
        result = await db.execute(
            select(ResearchRun).where(ResearchRun.id == run_id)
        )
        run = result.scalar_one_or_none()

        if not run:
            continue

        # Map workflow stage to ResearchStatus
        stage = node_state.get("current_stage")
        if stage:
            run.current_stage = stage
            run.progress = node_state.get("progress", 0.0)

            stage_to_status = {
                "planning": ResearchStatus.PLANNING,
                "researching": ResearchStatus.RESEARCHING,
                "verifying": ResearchStatus.VERIFYING,
                "synthesizing": ResearchStatus.SYNTHESIZING,
                "writing": ResearchStatus.WRITING,
                "evaluating": ResearchStatus.EVALUATING,
                "completed": ResearchStatus.COMPLETED,
                "failed": ResearchStatus.FAILED,
                "partial": ResearchStatus.COMPLETED,
                "budget_exhausted": ResearchStatus.COMPLETED,
                "cancelled": ResearchStatus.CANCELLED,
                "interrupted": ResearchStatus.FAILED,
            }

            if stage in stage_to_status:
                run.status = stage_to_status[stage]

            if stage in ("completed", "failed", "partial", "budget_exhausted", "cancelled", "interrupted"):
                run.completed_at = datetime.now(utc)

        # Update budget usage
        budget = node_state.get("budget")
        if budget:
            run.config["budget_usage"] = budget

        # Create checkpoint for durability
        await create_checkpoint(run_id, node_name, node_state, db)

        await db.commit()


async def create_checkpoint(
    run_id: UUID,
    node_name: str,
    state_data: dict[str, Any],
    db: AsyncSession
) -> None:
    """Create a workflow checkpoint for durability."""
    from datetime import datetime, timezone
    from uuid import uuid4
    utc = timezone.utc

    # Serialize state for storage (exclude internal fields)
    serializable_state = {k: v for k, v in state_data.items() if not k.startswith("_")}

    checkpoint = ResearchCheckpoint(
        id=uuid4(),
        run_id=run_id,
        node_name=node_name,
        state_data=serializable_state,
        created_at=datetime.now(utc),
    )

    db.add(checkpoint)

    # Clean up old checkpoints (keep last 10 per run)
    await cleanup_old_checkpoints(run_id, db, keep=10)


async def cleanup_old_checkpoints(run_id: UUID, db: AsyncSession, keep: int = 10) -> None:
    """Remove old checkpoints beyond the keep limit."""
    from sqlalchemy import delete

    # Get checkpoint IDs to keep
    result = await db.execute(
        select(ResearchCheckpoint.id)
        .where(ResearchCheckpoint.run_id == run_id)
        .order_by(ResearchCheckpoint.created_at.desc())
        .limit(keep)
    )
    keep_ids = [row[0] for row in result.fetchall()]

    if len(keep_ids) >= keep:
        # Delete older checkpoints
        await db.execute(
            delete(ResearchCheckpoint)
            .where(ResearchCheckpoint.run_id == run_id)
            .where(ResearchCheckpoint.id.not_in(keep_ids))
        )


@shared_task
def cleanup_old_runs() -> None:
    """Periodic task to clean up old research runs."""
    asyncio.run(_cleanup_old_runs_async())


async def _cleanup_old_runs_async() -> None:
    """Async cleanup of old runs."""
    from datetime import datetime, timedelta, timezone
    utc = timezone.utc

    async with WorkerAsyncSession() as db:
        cutoff = datetime.now(utc) - timedelta(days=30)

        # Delete old completed/failed runs and their checkpoints
        result = await db.execute(
            select(ResearchRun.id)
            .where(ResearchRun.completed_at < cutoff)
            .where(ResearchRun.status.in_([
                ResearchStatus.COMPLETED,
                ResearchStatus.FAILED,
                ResearchStatus.CANCELLED
            ]))
            .limit(100)
        )
        run_ids = [row[0] for row in result.fetchall()]

        for run_id in run_ids:
            # Delete checkpoints
            from sqlalchemy import delete
            await db.execute(
                delete(ResearchCheckpoint)
                .where(ResearchCheckpoint.run_id == run_id)
            )
            # Delete run
            await db.execute(
                delete(ResearchRun)
                .where(ResearchRun.id == run_id)
            )

        await db.commit()
        logger.info(f"Cleaned up {len(run_ids)} old research runs")
