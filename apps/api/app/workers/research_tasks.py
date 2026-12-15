import asyncio
import logging
from uuid import UUID
from celery import shared_task
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from app.core.config import settings
from app.core.database import Base
from app.models.research import ResearchRun, ResearchStatus
from app.workflows.research_graph import run_research_workflow

logger = logging.getLogger(__name__)

# Create async engine for worker
worker_engine = create_async_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

WorkerAsyncSession = sessionmaker(
    worker_engine, class_=AsyncSession, expire_on_commit=False
)


async def get_worker_db() -> AsyncSession:
    async with WorkerAsyncSession() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def start_research_task(self, run_id: str):
    """Start a research workflow for the given run_id."""
    try:
        asyncio.run(_run_research_async(run_id))
    except Exception as exc:
        logger.exception(f"Research task failed for run {run_id}: {exc}")
        # Retry on failure
        raise self.retry(exc=exc)


async def _run_research_async(run_id: str):
    """Async function to run the research workflow."""
    async with WorkerAsyncSession() as db:
        # Get the research run
        result = await db.execute(select(ResearchRun).where(ResearchRun.id == UUID(run_id)))
        run = result.scalar_one_or_none()

        if not run:
            logger.error(f"Research run {run_id} not found")
            return

        if run.status != ResearchStatus.CREATED:
            logger.warning(f"Research run {run_id} not in CREATED status: {run.status}")
            return

        # Update status to PLANNING
        run.status = ResearchStatus.PLANNING
        run.started_at = run.started_at  # Will be set by workflow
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
            run.completed_at = run.completed_at  # Will be set by workflow
            await db.commit()
            raise


@shared_task
def cleanup_old_runs():
    """Periodic task to clean up old research runs."""
    # Implementation for cleanup
    pass