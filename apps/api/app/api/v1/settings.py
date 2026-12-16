from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.v1.auth import get_current_active_user
from app.core.config import settings
from app.models.user import User

router = APIRouter()


class ModelConfig(BaseModel):
    fast_model: str
    strong_model: str
    provider_base_url: str
    has_api_key: bool


class ResearchConfig(BaseModel):
    max_model_calls: int
    max_input_tokens: int
    max_output_tokens: int
    max_tool_calls: int
    max_concurrent_tasks: int
    max_sources: int
    max_execution_time_seconds: int
    max_agent_retries: int
    max_report_revisions: int
    max_estimated_cost_usd: float


class ServicesConfig(BaseModel):
    has_tavily: bool
    has_brave_search: bool
    has_arxiv: bool
    has_openalex: bool
    has_crossref: bool


@router.get("/models", response_model=ModelConfig)
async def get_model_config(current_user: User = Depends(get_current_active_user)) -> ModelConfig:
    return ModelConfig(
        fast_model=settings.FAST_MODEL,
        strong_model=settings.STRONG_MODEL,
        provider_base_url=settings.MODEL_PROVIDER_BASE_URL,
        has_api_key=bool(settings.MODEL_PROVIDER_API_KEY),
    )


@router.get("/research", response_model=ResearchConfig)
async def get_research_config(current_user: User = Depends(get_current_active_user)) -> ResearchConfig:
    return ResearchConfig(
        max_model_calls=settings.MAX_MODEL_CALLS,
        max_input_tokens=settings.MAX_INPUT_TOKENS,
        max_output_tokens=settings.MAX_OUTPUT_TOKENS,
        max_tool_calls=settings.MAX_TOOL_CALLS,
        max_concurrent_tasks=settings.MAX_CONCURRENT_TASKS,
        max_sources=settings.MAX_SOURCES,
        max_execution_time_seconds=settings.MAX_EXECUTION_TIME_SECONDS,
        max_agent_retries=settings.MAX_AGENT_RETRIES,
        max_report_revisions=settings.MAX_REPORT_REVISIONS,
        max_estimated_cost_usd=settings.MAX_ESTIMATED_COST_USD,
    )


@router.get("/services", response_model=ServicesConfig)
async def get_services_config(current_user: User = Depends(get_current_active_user)) -> ServicesConfig:
    return ServicesConfig(
        has_tavily=bool(settings.TAVILY_API_KEY),
        has_brave_search=bool(settings.BRAVE_SEARCH_API_KEY),
        has_arxiv=bool(settings.ARXIV_API_KEY),
        has_openalex=bool(settings.OPENALEX_API_KEY),
        has_crossref=bool(settings.CROSSREF_API_KEY),
    )
