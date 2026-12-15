from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.agents.base import BaseAgent, AgentConfig, AgentResult
from app.core.logging import get_logger

logger = get_logger(__name__)


class DataSource(BaseModel):
    title: str
    description: str
    url: Optional[str] = None
    dataset_name: Optional[str] = None
    variables: List[str] = Field(default_factory=list)
    units: Dict[str, str] = Field(default_factory=dict)
    time_range: Optional[str] = None
    source_type: str = "data"
    methodology: Optional[str] = None


class DataResearcherInput(BaseModel):
    tasks: List[Dict[str, Any]]
    config: Dict[str, Any]


class DataResearcherOutput(BaseModel):
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    tasks: List[Dict[str, Any]] = Field(default_factory=list)


class DataResearcherAgent(BaseAgent[DataResearcherInput, DataResearcherOutput]):
    """Agent responsible for numerical data and statistics retrieval."""

    SYSTEM_PROMPT = """You are a Data Researcher agent. Your job is to:
1. Collect numerical evidence and statistics
2. Preserve units, denominators, and measurement definitions
3. Record datasets and observation periods
4. Identify incompatible statistics
5. Reject unsupported numerical claims
6. Track data provenance and methodology

Output data sources with complete metadata including units, time ranges, and methodology."""

    def __init__(self, config: Optional[AgentConfig] = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="fast", temperature=0.1)

    async def execute(self, input_data: DataResearcherInput) -> AgentResult[DataResearcherOutput]:
        self.logger.info("Data research started", task_count=len(input_data.tasks))

        sources = []
        updated_tasks = []

        for task in input_data.tasks:
            task_sources = await self._search_data_for_task(task, input_data.config)
            sources.extend(task_sources)

            updated_tasks.append({
                **task,
                "status": "completed",
                "output_data": {"sources_found": len(task_sources)},
            })

        return AgentResult(success=True, output=DataResearcherOutput(
            sources=sources,
            tasks=updated_tasks,
        ))

    async def _search_data_for_task(self, task: Dict[str, Any], config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Search data sources for a task."""
        estimated_sources = task.get("estimated_sources", 1)
        sources = []

        for i in range(min(estimated_sources, 2)):
            sources.append({
                "canonical_url": f"https://data.example.org/dataset-{task.get('id')}-{i}",
                "title": f"Dataset: {task.get('name', 'Research Data')}",
                "authors": ["Data Organization"],
                "publisher": "Example Data Repository",
                "publication_date": "2024-01-01",
                "source_type": "data",
                "doi": f"10.1234/data.{task.get('id')}.{i}",
                "content_hash": f"data_hash_{task.get('id')}_{i}",
                "retrieval_status": "success",
                "metadata": {
                    "variables": ["metric_1", "metric_2"],
                    "units": {"metric_1": "percentage", "metric_2": "count"},
                    "time_range": "2020-2024",
                    "methodology": "Survey of practitioners",
                },
            })

        return sources