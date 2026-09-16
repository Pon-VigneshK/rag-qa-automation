"""The QE pipeline - the full flow from feature request to pull request.

    Jira story  ->  AI Planner Agent  ->  Execution Plan
                         |                     |
                 Enterprise Knowledge     Specialized Agents
                                               |
                                          Tool Layer
                                               |
                                      AI Validation Loop
                                               |
                                        Quality gates?
                                        /            \\
                                      yes             no
                                       |               |
                              Pull Request      AI fixes failures
                                       |               |
                             Engineer Review   (back to validation)
"""
# Import json to write run records
import json
# Import typing helpers for readable signatures
from typing import Any, Callable, Dict, List, Optional
# Import Path for artifact writing
from pathlib import Path
# Import the planner
from orchestration.planner import planner_agent
# Import the agents
from orchestration.agents import get_agent
# Import the validation loop
from orchestration.validation import ValidationLoop
# Import the pull request tooling
from orchestration.tools.pull_request_review import prepare_pull_request
# Import the data model
from orchestration.models import (
    ExecutionPlan, FeatureRequest, PipelineRun, PipelineStage, TaskStatus,
)
# Import the pipeline configuration
from orchestration.config import pipeline_config
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)


class QEPipeline:
    """Runs a feature request through planning, execution, validation and packaging."""

    def __init__(self, config=None):
        """
        Initialize the pipeline.

        Args:
            config: Pipeline configuration (defaults to the shared instance)
        """
        # Configuration drives the tool layer and the gate list
        self.config = config or pipeline_config
        # The planner turns requests into plans
        self.planner = planner_agent
        # The validation loop owns the fix cycle
        self.validation = ValidationLoop(self.config)
        logger.info("Initialized QE pipeline")

    def run(
        self,
        request: FeatureRequest,  # The feature request to work through
        skip_validation: bool = False,  # Stop after the agents produce their work
        create_pull_request: bool = True,  # Package the result when the gates pass
        on_event: Optional[Callable[[str, Dict[str, Any]], None]] = None  # Progress callback
    ) -> PipelineRun:
        """
        Run the full pipeline for one feature request.

        Args:
            request: The feature request
            skip_validation: Skip the validation loop (useful for design-only runs)
            create_pull_request: Package the changes when every gate passes
            on_event: Called with (event_name, payload) as the run progresses

        Returns:
            The run record
        """
        # Start the run record
        run = PipelineRun(request=request)
        emit = on_event or (lambda name, payload: None)

        logger.info(f"=== Pipeline run {run.id}: {request.title} ===")
        emit("run_started", {"run_id": run.id, "title": request.title})

        # --- Stage 1: planning -------------------------------------------------
        try:
            run.stage = PipelineStage.PLANNING
            run.plan = self.planner.plan(request)
            emit("plan_ready", {"tasks": len(run.plan.tasks), "rationale": run.plan.rationale})
        except Exception as e:
            # Without a plan there is nothing to execute
            logger.error(f"Planning failed: {e}")
            run.errors.append(f"Planning failed: {e}")
            run.finish(PipelineStage.FAILED)
            emit("run_failed", {"stage": "planning", "error": str(e)})
            return run

        # --- Stage 2: execution ------------------------------------------------
        run.stage = PipelineStage.EXECUTION
        self._execute_plan(run, emit)

        # A run where every task failed has produced nothing worth validating
        if run.plan.tasks and not any(result.success for result in run.results.values()):
            run.errors.append("Every task failed - see the individual task errors")
            run.finish(PipelineStage.FAILED)
            emit("run_failed", {"stage": "execution", "error": "all tasks failed"})
            return run

        # --- Stage 3: validation ----------------------------------------------
        if skip_validation:
            logger.info("Validation skipped by request")
            run.finish(PipelineStage.AWAITING_REVIEW)
            emit("run_finished", {"stage": run.stage.value})
            self._write_record(run)
            return run

        run.stage = PipelineStage.VALIDATION
        emit("validation_started", {"gates": self.config.gates()})

        outcome = self.validation.run(
            request_title=request.title,
            on_progress=lambda report: emit("validation_pass", report.to_dict()),
        )
        run.validations = outcome["reports"]

        # Record any fix attempts alongside the task results
        for fix in outcome["fixes"]:
            run.results[f"fix-{fix.task_id}"] = fix

        # --- Stage 4: quality gate --------------------------------------------
        run.stage = PipelineStage.QUALITY_GATE

        if not outcome["passed"]:
            # The gates are the decision point: no pull request without green
            failing = [gate.name for gate in run.validations[-1].failures] if run.validations else []
            run.errors.append(f"Quality gates did not pass: {', '.join(failing)}")
            run.finish(PipelineStage.FAILED)
            emit("gates_failed", {"failing": failing})
            self._write_record(run)
            return run

        emit("gates_passed", {"passes": len(run.validations)})

        # --- Stage 5: pull request --------------------------------------------
        if create_pull_request:
            run.stage = PipelineStage.PULL_REQUEST
            run.pull_request = self._create_pull_request(run)
            emit("pull_request", run.pull_request or {})

        # The pipeline stops here by design - a human reviews and merges
        run.finish(PipelineStage.AWAITING_REVIEW)
        emit("run_finished", {"stage": run.stage.value})
        self._write_record(run)
        return run

    # ------------------------------------------------------------------
    # Stages
    # ------------------------------------------------------------------
    def _execute_plan(self, run: PipelineRun, emit: Callable):
        """
        Run every task in dependency order.

        Tasks whose dependencies failed are skipped rather than run against missing
        input, so a broken upstream task does not produce garbage downstream.
        """
        plan: ExecutionPlan = run.plan
        # Ids of tasks that completed successfully
        completed: List[str] = []
        request_text = run.request.to_prompt()

        # Keep going while any task is ready to run
        while True:
            ready = plan.ready_tasks(completed)
            if not ready:
                break

            for task in ready:
                # Mark the task running before handing it to its agent
                task.status = TaskStatus.RUNNING
                emit("task_started", {"task_id": task.id, "agent": task.agent.value,
                                      "description": task.description})

                # Collect what this task's dependencies produced
                prior = {
                    dependency: run.results[dependency].output
                    for dependency in task.depends_on
                    if dependency in run.results and run.results[dependency].success
                }

                try:
                    # Hand the task to its specialized agent
                    result = get_agent(task.agent).run(task, request_text, prior)
                except Exception as e:
                    # An agent that raises is a failed task, not a failed run
                    logger.error(f"Agent for task {task.id} raised: {e}")
                    task.status = TaskStatus.FAILED
                    run.errors.append(f"Task {task.id}: {e}")
                    emit("task_failed", {"task_id": task.id, "error": str(e)})
                    continue

                # Record the result and update the task state
                run.results[task.id] = result
                task.status = TaskStatus.COMPLETED if result.success else TaskStatus.FAILED

                if result.success:
                    completed.append(task.id)
                    emit("task_completed", {
                        "task_id": task.id,
                        "agent": task.agent.value,
                        "tool_calls": len(result.tool_calls),
                        "artifacts": sorted(result.artifacts),
                    })
                else:
                    run.errors.append(f"Task {task.id}: {result.error}")
                    emit("task_failed", {"task_id": task.id, "error": result.error})

        # Anything still pending had a dependency that never completed
        for task in plan.tasks:
            if task.status == TaskStatus.PENDING:
                task.status = TaskStatus.SKIPPED
                logger.warning(f"Task {task.id} skipped - a dependency did not complete")
                emit("task_skipped", {"task_id": task.id, "depends_on": task.depends_on})

    def _create_pull_request(self, run: PipelineRun) -> Dict[str, Any]:
        """Package the run's changes as a pull request for a human to open."""
        try:
            # Build the description from what the agents actually did
            return prepare_pull_request(
                title=f"QE: {run.request.title}",
                description=self.build_pr_description(run),
            )
        except Exception as e:
            # Failing to package is worth recording but does not undo the work
            logger.error(f"Could not prepare the pull request: {e}")
            run.errors.append(f"Pull request packaging failed: {e}")
            return {"created": False, "error": str(e)}

    def build_pr_description(self, run: PipelineRun) -> str:
        """
        Write the pull request body from the run record.

        Args:
            run: The pipeline run

        Returns:
            Markdown description
        """
        request = run.request
        lines: List[str] = []

        # What this change is for
        if request.ticket_key:
            lines.append(f"**Ticket:** {request.ticket_key}")
        lines += ["", "## Summary", request.description.strip(), ""]

        # What each agent contributed
        lines.append("## What the agents produced")
        for task in (run.plan.tasks if run.plan else []):
            result = run.results.get(task.id)
            if not result or not result.success:
                continue
            lines.append(f"### {task.agent.value.replace('_', ' ').title()}")
            lines.append(task.description)
            lines.append("")
            # Keep the PR readable - the full output lives in the run record
            lines.append(result.output[:1500] + ("…" if len(result.output) > 1500 else ""))
            lines.append("")

        # Files that were written
        artifacts = sorted({path for result in run.results.values() for path in result.artifacts})
        if artifacts:
            lines += ["## Files written", *[f"- `{path}`" for path in artifacts], ""]

        # The gate results that justified opening this
        if run.validations:
            final = run.validations[-1]
            lines += ["## Quality gates", ""]
            for gate in final.gates:
                icon = {"passed": "✅", "failed": "❌", "skipped": "⏭️", "error": "⚠️"}.get(gate.status.value, "•")
                lines.append(f"- {icon} **{gate.name}** - {gate.summary}")
            if len(run.validations) > 1:
                lines += ["", f"Gates went green after {len(run.validations) - 1} fix cycle(s)."]
            lines.append("")

        # Be explicit that a human still owns the decision
        lines += [
            "---",
            "",
            f"Generated by the QE AI pipeline (run `{run.id}`). "
            "A human must review this before it is merged.",
        ]

        return "\n".join(lines)

    def _write_record(self, run: PipelineRun):
        """Write the run record to disk so a run can be inspected or replayed."""
        try:
            # One JSON file per run, under the configured artifacts directory
            directory = self.config.artifacts_dir / "runs"
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"{run.id}.json"
            path.write_text(json.dumps(run.to_dict(), indent=2, default=str), encoding="utf-8")
            logger.info(f"Run record written to {path}")
        except OSError as e:
            # Losing the record is not worth failing the run over
            logger.error(f"Could not write the run record: {e}")


# Create a global pipeline instance shared by the CLI and the UI
qe_pipeline = QEPipeline()
