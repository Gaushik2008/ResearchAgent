from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "research_agent",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.research_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=settings.MAX_EXECUTION_TIME_SECONDS + 300,
    task_soft_time_limit=settings.MAX_EXECUTION_TIME_SECONDS + 60,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,
    result_expires=3600,
    task_routes={
        "app.workers.research_tasks.start_research_task": {"queue": "research"},
        "app.workers.research_tasks.*": {"queue": "research"},
    },
)

# Optional: Configure Flower for monitoring
# celery_app.conf.update(
#     flower_url_prefix="/flower",
#     flower_basic_auth=["admin:password"],
# )
