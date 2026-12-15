from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from uuid import UUID

from app.agents.base import BaseAgent, AgentConfig, AgentResult
from app.core.logging import get_logger

logger = get_logger(__name__)


class ResearchSubquestion(BaseModel):
    id: str
    question: str
    rationale: str
    priority: int = 1
    required_evidence_types: List[str] = Field(default_factory=list)


class ResearchTaskPlan(BaseModel):
    id: str
    name: str
    description: str
    agent_type: str  # web_researcher, academic_researcher, data_researcher
    subquestion_ids: List[str]
    dependencies: List[str] = Field(default_factory=list)
    priority: int = 1
    estimated_sources: int = 3


class ResearchPlan(BaseModel):
    objective: str
    research_questions: List[ResearchSubquestion]
    tasks: List[ResearchTaskPlan]
    constraints: Dict[str, Any] = Field(default_factory=dict)
    completion_criteria: List[str] = Field(default_factory=list)


class PlannerInput(BaseModel):
    question: str
    mode: str
    config: Dict[str, Any]


class PlannerAgent(BaseAgent[PlannerInput, ResearchPlan]):
    """Agent responsible for creating research plans from user questions."""

    SYSTEM_PROMPT = """You are a Research Planner agent. Your job is to decompose a user's research question into a structured research plan.

Given a research question and mode (quick/standard/deep), you must:
1. Identify the core research objective
2. Break it down into specific, answerable subquestions
3. Create research tasks with appropriate agent assignments
4. Define task dependencies
5. Set constraints based on the mode

Research Modes:
- QUICK: 3-5 subquestions, 5-10 tasks, max 10 sources, focus on web sources
- STANDARD: 5-8 subquestions, 10-20 tasks, max 30 sources, web + academic sources
- DEEP: 8-15 subquestions, 20-40 tasks, max 50 sources, web + academic + data sources

Agent Types:
- web_researcher: General web search, news, blogs, documentation
- academic_researcher: Academic papers, preprints, peer-reviewed literature
- data_researcher: Numerical data, statistics, datasets, measurements

Output a valid ResearchPlan with all fields populated. Ensure task dependencies form a valid DAG."""

    def __init__(self, config: Optional[AgentConfig] = None):
        super().__init__(config)
        self.config = config or AgentConfig(model="fast", temperature=0.2)

    async def execute(self, input_data: PlannerInput) -> AgentResult[ResearchPlan]:
        self.logger.info("Planning research", question=input_data.question[:100], mode=input_data.mode)

        # For now, create a structured plan based on the question and mode
        # Real implementation would call an LLM
        plan = self._create_plan(input_data)

        return AgentResult(success=True, output=plan)

    def _create_plan(self, input_data: PlannerInput) -> ResearchPlan:
        """Create a research plan based on the question and mode."""
        mode = input_data.mode.lower()
        max_sources = input_data.config.get("max_sources", 30)

        if mode == "quick":
            num_subquestions = 3
            num_tasks = 6
            source_types = ["web"]
        elif mode == "deep":
            num_subquestions = 10
            num_tasks = 25
            source_types = ["web", "academic", "data"]
        else:  # standard
            num_subquestions = 6
            num_tasks = 15
            source_types = ["web", "academic"]

        # Generate subquestions based on the question
        subquestions = self._generate_subquestions(input_data.question, num_subquestions)
        tasks = self._generate_tasks(subquestions, source_types, num_tasks, max_sources)

        return ResearchPlan(
            objective=input_data.question,
            research_questions=subquestions,
            tasks=tasks,
            constraints={
                "max_sources": max_sources,
                "max_time_seconds": input_data.config.get("max_time_seconds", 1800),
                "source_types": source_types,
            },
            completion_criteria=[
                f"At least {len(subquestions)} subquestions addressed",
                f"Minimum {max_sources // 2} verified sources",
                "All claims have supporting evidence",
                "Contradictions identified and documented",
            ],
        )

    def _generate_subquestions(self, question: str, count: int) -> List[ResearchSubquestion]:
        """Generate research subquestions from the main question."""
        # This is a simplified version - real implementation would use LLM
        base_subquestions = [
            "What are the current capabilities demonstrated in this domain?",
            "What are the known limitations and failure modes?",
            "What empirical evaluations or benchmarks exist?",
            "What are the key technical approaches or architectures?",
            "What do experts and practitioners report about real-world usage?",
            "What are the recent developments and trends?",
            "What are the open problems and research gaps?",
            "How do different approaches compare?",
            "What are the practical implications for deployment?",
            "What are the ethical, safety, or societal considerations?",
        ]

        subquestions = []
        for i in range(min(count, len(base_subquestions))):
            subquestions.append(ResearchSubquestion(
                id=f"sq_{i+1}",
                question=base_subquestions[i],
                rationale=f"Addresses a key aspect of: {question}",
                priority=i + 1,
                required_evidence_types=["empirical", "expert_opinion", "benchmark"],
            ))

        return subquestions

    def _generate_tasks(
        self,
        subquestions: List[ResearchSubquestion],
        source_types: List[str],
        num_tasks: int,
        max_sources: int,
    ) -> List[ResearchTaskPlan]:
        """Generate research tasks for the subquestions."""
        tasks = []
        task_id = 1

        for sq in subquestions:
            # Determine which agent types to use based on available source types
            agent_types = []
            if "web" in source_types:
                agent_types.append("web_researcher")
            if "academic" in source_types:
                agent_types.append("academic_researcher")
            if "data" in source_types:
                agent_types.append("data_researcher")

            # Distribute tasks across agent types
            for agent_type in agent_types:
                if task_id > num_tasks:
                    break

                tasks.append(ResearchTaskPlan(
                    id=f"task_{task_id}",
                    name=f"{agent_type}: {sq.question[:50]}...",
                    description=f"Research subquestion {sq.id} using {agent_type}",
                    agent_type=agent_type,
                    subquestion_ids=[sq.id],
                    dependencies=[],
                    priority=sq.priority,
                    estimated_sources=max(1, max_sources // num_tasks),
                ))
                task_id += 1

        return tasks