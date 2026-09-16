"""Data model for the agentic QE pipeline.

These types are the contract between the planner, the specialized agents, the tool
layer and the validation loop. Everything is serialisable so a run can be written to
disk, replayed, or rendered in the UI.
"""
# Import dataclasses for the plain-data structures
from dataclasses import dataclass, field, asdict
# Import datetime for run timestamps
from datetime import datetime, timezone
# Import enum for the closed sets of values
from enum import Enum
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import uuid for stable identifiers
import uuid


class AgentRole(str, Enum):
    """The specialized agents a task can be assigned to."""

    # Designs test cases and scenarios from a feature description
    TEST_DESIGN = "test_design"
    # Writes the automation code that implements those tests
    CODE = "code"
    # Decides what existing coverage the change puts at risk
    REGRESSION = "regression"
    # Reviews a diff or a generated artifact before it goes out
    REVIEW = "review"


class TaskStatus(str, Enum):
    """Lifecycle of a single task in the execution plan."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class GateStatus(str, Enum):
    """Outcome of a quality gate."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"


class PipelineStage(str, Enum):
    """Where a run got to, mirroring the architecture diagram."""

    PLANNING = "planning"
    EXECUTION = "execution"
    VALIDATION = "validation"
    QUALITY_GATE = "quality_gate"
    PULL_REQUEST = "pull_request"
    AWAITING_REVIEW = "awaiting_review"
    FAILED = "failed"


def _now() -> str:
    """Current UTC timestamp as an ISO string."""
    # A timezone-aware timestamp keeps run records comparable across machines
    return datetime.now(timezone.utc).isoformat()


def _short_id() -> str:
    """Short unique identifier for tasks and runs."""
    # Eight hex characters is plenty to disambiguate within one run
    return uuid.uuid4().hex[:8]


@dataclass
class FeatureRequest:
    """The Jira story or feature request that starts a run."""

    # Short title, typically the Jira summary
    title: str
    # Full description / acceptance criteria
    description: str
    # Optional Jira key such as EHR-1423
    ticket_key: Optional[str] = None
    # Free-form labels used to steer the planner (e.g. "fhir", "security")
    labels: List[str] = field(default_factory=list)
    # Paths the change is expected to touch, when known
    target_paths: List[str] = field(default_factory=list)

    def to_prompt(self) -> str:
        """Render the request as prompt text."""
        # Build the block the planner and agents read
        lines = [f"Title: {self.title}"]
        if self.ticket_key:
            lines.append(f"Ticket: {self.ticket_key}")
        if self.labels:
            lines.append(f"Labels: {', '.join(self.labels)}")
        if self.target_paths:
            lines.append(f"Likely affected paths: {', '.join(self.target_paths)}")
        lines.append("")
        lines.append("Description:")
        lines.append(self.description)
        return "\n".join(lines)


@dataclass
class Task:
    """One unit of work in the execution plan."""

    # What the agent must produce
    description: str
    # Which specialized agent owns it
    agent: AgentRole
    # Stable identifier used for dependencies
    id: str = field(default_factory=_short_id)
    # Task ids that must complete first
    depends_on: List[str] = field(default_factory=list)
    # Knowledge sources the planner judged relevant
    knowledge_sources: List[str] = field(default_factory=list)
    # Tools the agent is allowed to use for this task
    tools: List[str] = field(default_factory=list)
    # What a good result looks like
    acceptance: str = ""
    # Current lifecycle state
    status: TaskStatus = TaskStatus.PENDING

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the task."""
        # asdict handles the nested enums via their str base
        return asdict(self)


@dataclass
class ExecutionPlan:
    """The planner's output: an ordered set of tasks with their rationale."""

    # The request this plan implements
    request: FeatureRequest
    # The tasks to execute
    tasks: List[Task] = field(default_factory=list)
    # The planner's short explanation of its approach
    rationale: str = ""
    # Knowledge sources the planner consulted while planning
    knowledge_used: List[str] = field(default_factory=list)
    # When the plan was produced
    created_at: str = field(default_factory=_now)

    def ready_tasks(self, completed: List[str]) -> List[Task]:
        """
        Tasks whose dependencies are all satisfied and that have not run yet.

        Args:
            completed: Ids of tasks that finished successfully

        Returns:
            Tasks that can start now
        """
        # A task is ready when it is pending and every dependency has completed
        return [
            task for task in self.tasks
            if task.status == TaskStatus.PENDING
            and all(dependency in completed for dependency in task.depends_on)
        ]

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the plan."""
        return {
            "request": asdict(self.request),
            "tasks": [task.to_dict() for task in self.tasks],
            "rationale": self.rationale,
            "knowledge_used": self.knowledge_used,
            "created_at": self.created_at,
        }


@dataclass
class ToolCall:
    """A single tool invocation made during a run."""

    # Tool name as the agent called it
    tool: str
    # Arguments the agent supplied
    arguments: Dict[str, Any]
    # "success" or "error"
    status: str
    # Whatever the tool returned, as text
    output: str
    # When the call was made
    at: str = field(default_factory=_now)


@dataclass
class AgentResult:
    """What a specialized agent produced for one task."""

    # The task this result belongs to
    task_id: str
    # Which agent produced it
    agent: AgentRole
    # The agent's answer - test cases, code, a review, a risk assessment
    output: str
    # Whether the agent completed its task
    success: bool = True
    # Files the agent wants written, mapping path to content
    artifacts: Dict[str, str] = field(default_factory=dict)
    # Tools the agent called while working
    tool_calls: List[ToolCall] = field(default_factory=list)
    # Knowledge sources that informed the answer
    knowledge_used: List[str] = field(default_factory=list)
    # Error detail when success is False
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the result."""
        return {
            "task_id": self.task_id,
            "agent": self.agent.value,
            "output": self.output,
            "success": self.success,
            "artifacts": sorted(self.artifacts),
            "tool_calls": [asdict(call) for call in self.tool_calls],
            "knowledge_used": self.knowledge_used,
            "error": self.error,
        }


@dataclass
class GateResult:
    """The outcome of one quality gate."""

    # Gate name, e.g. "unit_tests"
    name: str
    # Whether it passed
    status: GateStatus
    # Human readable summary
    summary: str = ""
    # Raw output from the underlying command, trimmed for storage
    details: str = ""
    # How many checks ran, passed and failed, when the tool reports them
    totals: Dict[str, int] = field(default_factory=dict)

    @property
    def blocking(self) -> bool:
        """True when this gate should stop the pipeline."""
        # Skipped gates never block; an errored gate does, because we cannot tell
        return self.status in (GateStatus.FAILED, GateStatus.ERROR)


@dataclass
class ValidationReport:
    """One pass through the validation loop."""

    # Which attempt this was, starting at 1
    iteration: int
    # Result per gate
    gates: List[GateResult] = field(default_factory=list)
    # When the pass ran
    at: str = field(default_factory=_now)

    @property
    def passed(self) -> bool:
        """True when no gate is blocking."""
        # Every gate must be non-blocking for the pass to succeed
        return all(not gate.blocking for gate in self.gates)

    @property
    def failures(self) -> List[GateResult]:
        """The gates that are blocking."""
        return [gate for gate in self.gates if gate.blocking]

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the report."""
        return {
            "iteration": self.iteration,
            "passed": self.passed,
            "at": self.at,
            "gates": [
                {
                    "name": gate.name,
                    "status": gate.status.value,
                    "summary": gate.summary,
                    "totals": gate.totals,
                }
                for gate in self.gates
            ],
        }


@dataclass
class PipelineRun:
    """The full record of one pipeline execution."""

    # The request that started it
    request: FeatureRequest
    # Unique run identifier
    id: str = field(default_factory=_short_id)
    # How far the run got
    stage: PipelineStage = PipelineStage.PLANNING
    # The plan the planner produced
    plan: Optional[ExecutionPlan] = None
    # Results keyed by task id
    results: Dict[str, AgentResult] = field(default_factory=dict)
    # One report per validation pass
    validations: List[ValidationReport] = field(default_factory=list)
    # Pull request details once one is generated
    pull_request: Optional[Dict[str, Any]] = None
    # Anything that went wrong at the run level
    errors: List[str] = field(default_factory=list)
    # When the run started and finished
    started_at: str = field(default_factory=_now)
    finished_at: Optional[str] = None

    @property
    def succeeded(self) -> bool:
        """True when the run reached a pull request awaiting human review."""
        # The pipeline deliberately stops at human review - that is success
        return self.stage in (PipelineStage.PULL_REQUEST, PipelineStage.AWAITING_REVIEW)

    def finish(self, stage: PipelineStage):
        """Mark the run finished at the given stage."""
        # Record the terminal stage and the finish time
        self.stage = stage
        self.finished_at = _now()

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the whole run for storage or display."""
        return {
            "id": self.id,
            "stage": self.stage.value,
            "succeeded": self.succeeded,
            "request": asdict(self.request),
            "plan": self.plan.to_dict() if self.plan else None,
            "results": {task_id: result.to_dict() for task_id, result in self.results.items()},
            "validations": [report.to_dict() for report in self.validations],
            "pull_request": self.pull_request,
            "errors": self.errors,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }
