"""AI Planner Agent - turns a feature request into an execution plan."""
# Import json to parse the model's structured plan
import json
# Import re to recover JSON from a response that wrapped it in prose
import re
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import the Bedrock client
from core.bedrock_client import bedrock_client
# Import the knowledge layer
from knowledge.enterprise_knowledge import enterprise_knowledge
# Import the agent catalogue so the planner knows who it can assign work to
from orchestration.agents import describe_agents
# Import the tool registry so the planner knows what tools exist
from orchestration.tools import tool_registry
# Import the data model
from orchestration.models import AgentRole, ExecutionPlan, FeatureRequest, Task
# Import settings for generation limits
from config.settings import settings
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# The planner's standing instructions
PLANNER_SYSTEM_PROMPT = (
    "You are the planning agent for a quality engineering system. You turn a feature "
    "request into an execution plan that specialized agents carry out.\n\n"
    "Principles:\n"
    "- Plan the smallest set of tasks that actually covers the request. Three good "
    "tasks beat eight busy ones.\n"
    "- Assign each task to the agent whose brief fits it. Do not give design work to "
    "the code agent or code work to the review agent.\n"
    "- Use dependencies to order the work: design before implementation, implementation "
    "before review. Independent tasks should have no dependency so they can run in "
    "parallel.\n"
    "- Name the knowledge sources each task needs. A task that needs the API contract "
    "should say so rather than searching everything.\n"
    "- Give each task acceptance criteria concrete enough that the reviewing agent can "
    "tell whether it was met.\n"
    "- If the request is too vague to plan, say so in the rationale and produce the one "
    "task that would resolve the ambiguity, rather than guessing at five.\n\n"
    "Respond with JSON only - no prose, no markdown fences."
)

# The JSON shape the planner must produce
PLAN_SCHEMA = """{
  "rationale": "two or three sentences on your approach and any risk you see",
  "tasks": [
    {
      "id": "t1",
      "description": "what the agent must produce, specifically",
      "agent": "test_design | code | regression | review",
      "depends_on": ["t0"],
      "knowledge_sources": ["test_cases", "api_specs"],
      "tools": ["search_knowledge", "read_file"],
      "acceptance": "how to tell this task succeeded"
    }
  ]
}"""


class PlannerAgent:
    """Breaks a feature request into an ordered, agent-assigned execution plan."""

    def __init__(self):
        """Wire the planner to the model, knowledge and agent catalogue."""
        # Model access
        self.client = bedrock_client
        # Knowledge access - the planner reads before it plans
        self.knowledge = enterprise_knowledge
        logger.info("Initialized AI Planner Agent")

    def plan(
        self,
        request: FeatureRequest,  # The feature request to plan for
        max_tasks: int = 8  # Upper bound on plan size
    ) -> ExecutionPlan:
        """
        Produce an execution plan for a feature request.

        Args:
            request: The feature request
            max_tasks: Maximum number of tasks to allow in the plan

        Returns:
            The execution plan
        """
        logger.info(f"Planning: {request.title}")

        # Read the knowledge base first - the plan should reflect what exists
        context = self.knowledge.build_context(
            f"{request.title}\n{request.description}",
            max_chars=8000,
        )

        # Ask the model for a plan
        prompt = self._build_prompt(request, context["context_text"], max_tasks)
        response = self.client.generate_text(
            prompt=prompt,
            system_prompt=PLANNER_SYSTEM_PROMPT,
            max_tokens=settings.max_tokens,
        )

        # Parse it, falling back to a sensible default plan if the JSON is unusable
        parsed = self._parse_plan(response)
        if parsed is None:
            logger.warning("Planner returned unparseable JSON - using the default plan")
            return self._default_plan(request, context["sources_used"])

        # Build the typed plan
        tasks = self._build_tasks(parsed.get("tasks", []), max_tasks)

        # A plan with no usable tasks is no plan at all
        if not tasks:
            logger.warning("Planner produced no valid tasks - using the default plan")
            return self._default_plan(request, context["sources_used"])

        plan = ExecutionPlan(
            request=request,
            tasks=tasks,
            rationale=parsed.get("rationale", ""),
            knowledge_used=context["sources_used"],
        )
        logger.info(f"Planned {len(plan.tasks)} task(s) for '{request.title}'")
        return plan

    def _build_prompt(self, request: FeatureRequest, context_text: str, max_tasks: int) -> str:
        """Assemble the planning prompt."""
        # Describe the agents, tools and knowledge the plan may draw on
        agents = "\n".join(
            f"- {agent['role']}: knowledge {', '.join(agent['knowledge'])}"
            for agent in describe_agents()
        )

        return "\n".join([
            "## Feature request",
            request.to_prompt(),
            "",
            "## Available agents",
            agents,
            "",
            "## Available knowledge sources",
            self.knowledge.catalogue_for_prompt(),
            "",
            "## Available tools",
            ", ".join(tool_registry.names()),
            "",
            "## What the knowledge base already says about this area",
            context_text or "(nothing relevant was found)",
            "",
            "## Your output",
            f"Produce at most {max_tasks} tasks as JSON matching this shape:",
            PLAN_SCHEMA,
        ])

    @staticmethod
    def _parse_plan(response: str) -> Optional[Dict[str, Any]]:
        """
        Parse the planner's JSON, tolerating markdown fences and surrounding prose.

        Args:
            response: The raw model response

        Returns:
            The parsed plan, or None when nothing parseable was found
        """
        # The happy path: the whole response is JSON
        text = (response or "").strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # Strip a markdown fence if the model added one
        fenced = re.search(r"```(?:json)?\s*(.+?)```", text, re.DOTALL)
        if fenced:
            try:
                return json.loads(fenced.group(1))
            except json.JSONDecodeError:
                pass

        # Last resort: the outermost JSON object in the response
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass

        return None

    @staticmethod
    def _build_tasks(raw_tasks: List[Dict[str, Any]], max_tasks: int) -> List[Task]:
        """
        Convert the planner's task dictionaries into typed tasks.

        Unknown agent roles and dangling dependencies are dropped rather than
        failing the run - a slightly smaller plan is better than no plan.
        """
        tasks: List[Task] = []
        # Map the planner's own ids (t1, t2, …) onto generated task ids
        id_map: Dict[str, str] = {}

        for raw in raw_tasks[:max_tasks]:
            description = (raw.get("description") or "").strip()
            # A task with no description cannot be executed
            if not description:
                continue

            # Resolve the agent role, skipping tasks assigned to something unknown
            try:
                role = AgentRole(raw.get("agent", "").strip().lower())
            except ValueError:
                logger.warning(f"Dropping task with unknown agent '{raw.get('agent')}'")
                continue

            task = Task(
                description=description,
                agent=role,
                knowledge_sources=[
                    source for source in raw.get("knowledge_sources", [])
                    if source in enterprise_knowledge.sources
                ],
                tools=[
                    tool for tool in raw.get("tools", [])
                    if tool in tool_registry.names()
                ],
                acceptance=(raw.get("acceptance") or "").strip(),
            )

            # Remember the planner's id so dependencies can be rewritten
            planner_id = str(raw.get("id") or f"t{len(tasks) + 1}")
            id_map[planner_id] = task.id
            task.depends_on = [str(dep) for dep in raw.get("depends_on", [])]
            tasks.append(task)

        # Rewrite dependencies onto the generated ids, dropping any that dangle
        for task in tasks:
            task.depends_on = [
                id_map[dependency] for dependency in task.depends_on if dependency in id_map
            ]

        return tasks

    @staticmethod
    def _default_plan(request: FeatureRequest, knowledge_used: List[str]) -> ExecutionPlan:
        """
        The fallback plan used when the model's plan cannot be used.

        It is the standard QE sequence - design, implement, assess regression risk,
        review - so a run still produces useful work instead of failing outright.
        """
        # Build the four standard tasks with the right dependencies
        design = Task(
            description=(
                f"Design the test scenarios needed for: {request.title}. "
                "Cover happy path, negative cases, boundaries and the failure modes "
                "the historical bugs show for this area."
            ),
            agent=AgentRole.TEST_DESIGN,
            acceptance="A numbered scenario list with preconditions, steps, expected results and priority.",
        )
        code = Task(
            description=(
                "Implement the designed scenarios as automated tests, matching the "
                "conventions of the existing suite, and run them."
            ),
            agent=AgentRole.CODE,
            depends_on=[design.id],
            acceptance="Test files written and the relevant suite run, with the result reported.",
        )
        regression = Task(
            description=(
                f"Assess what existing behaviour '{request.title}' puts at risk and "
                "name the regression suites to run."
            ),
            agent=AgentRole.REGRESSION,
            acceptance="A ranked risk list with specific suites or test ids, and any coverage gaps.",
        )
        review = Task(
            description="Review the generated tests and the resulting diff before a human sees them.",
            agent=AgentRole.REVIEW,
            depends_on=[code.id],
            acceptance="Findings by severity with concrete fixes, ending in APPROVE or REQUEST_CHANGES.",
        )

        return ExecutionPlan(
            request=request,
            tasks=[design, code, regression, review],
            rationale=(
                "Default plan: the planner's output could not be used, so the standard "
                "design → implement → regression → review sequence was applied."
            ),
            knowledge_used=knowledge_used,
        )


# Create a global planner instance shared by the pipeline
planner_agent = PlannerAgent()
