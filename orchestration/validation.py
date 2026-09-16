"""AI Validation Loop - run the quality gates, fix what fails, repeat.

This is the cycle in the architecture: run the suites, check the gates, and when a
gate fails send the failure back to the Code Agent, then re-run. The loop stops when
every gate passes or the fix budget runs out.
"""
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import the tool layer for suite execution
from orchestration.tools.test_execution import run_test_suite
# Import the agents
from orchestration.agents import get_agent
# Import the data model
from orchestration.models import (
    AgentRole, GateResult, GateStatus, Task, ValidationReport,
)
# Import the pipeline configuration
from orchestration.config import pipeline_config
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)


class ValidationLoop:
    """Runs the quality gates and drives the fix cycle."""

    def __init__(self, config=None):
        """
        Initialize the loop.

        Args:
            config: Pipeline configuration (defaults to the shared instance)
        """
        # Configuration decides which gates exist and how many fixes are allowed
        self.config = config or pipeline_config
        logger.info("Initialized AI validation loop")

    # ------------------------------------------------------------------
    # Gates
    # ------------------------------------------------------------------
    def run_gate(self, name: str) -> GateResult:
        """
        Run one quality gate.

        Args:
            name: Gate name, matching a configured suite

        Returns:
            The gate result
        """
        try:
            # Every gate is currently a configured command
            outcome = run_test_suite(name)
        except Exception as e:
            # A gate that cannot run is blocking: we cannot claim the code is good
            logger.error(f"Gate '{name}' could not run: {e}")
            return GateResult(
                name=name,
                status=GateStatus.ERROR,
                summary=f"{name}: could not run ({e})",
            )

        # Map the suite outcome onto a gate status
        status = {
            "passed": GateStatus.PASSED,
            "failed": GateStatus.FAILED,
            "skipped": GateStatus.SKIPPED,
        }.get(outcome["status"], GateStatus.ERROR)

        return GateResult(
            name=name,
            status=status,
            summary=outcome["summary"],
            details=outcome.get("output", ""),
            totals=outcome.get("totals", {}),
        )

    def run_gates(self, iteration: int = 1, gates: Optional[List[str]] = None) -> ValidationReport:
        """
        Run every configured quality gate once.

        Args:
            iteration: Which validation pass this is
            gates: Gate names to run (defaults to the configured list)

        Returns:
            The validation report for this pass
        """
        # Use the configured gate list unless the caller narrowed it
        names = gates if gates is not None else self.config.gates()
        logger.info(f"Validation pass {iteration}: running {len(names)} gate(s)")

        # Run them in order and collect the results
        report = ValidationReport(iteration=iteration)
        for name in names:
            result = self.run_gate(name)
            report.gates.append(result)
            logger.info(f"  {result.status.value.upper():<8} {result.summary}")

        return report

    # ------------------------------------------------------------------
    # Fix cycle
    # ------------------------------------------------------------------
    def build_fix_task(self, report: ValidationReport, request_title: str) -> Task:
        """
        Build the task that asks the Code Agent to fix the failing gates.

        Args:
            report: The failing validation report
            request_title: Title of the originating feature request

        Returns:
            A task for the Code Agent
        """
        # Give the agent the actual failure output, not just the gate name
        failures = []
        for gate in report.failures:
            failures.append(
                f"### Gate: {gate.name} ({gate.status.value})\n"
                f"{gate.summary}\n\n"
                f"Output:\n{gate.details[:6000]}"
            )

        description = "\n\n".join([
            f"The quality gates failed on validation pass {report.iteration} while "
            f"working on '{request_title}'. Diagnose and fix the root cause.",
            "",
            *failures,
            "",
            "Fix the underlying problem, then re-run the failing suite to confirm. "
            "Do not weaken assertions, add blanket waits or skip tests to get green. "
            "If a failure is a genuine product defect rather than a test problem, say "
            "so clearly and stop rather than changing the test to hide it.",
        ])

        return Task(
            description=description,
            agent=AgentRole.CODE,
            acceptance="The failing gate passes for the right reason, or the failure is explained as a product defect.",
        )

    def run(
        self,
        request_title: str,  # Title of the feature request being validated
        max_attempts: Optional[int] = None,  # Fix attempts allowed
        gates: Optional[List[str]] = None,  # Gates to run
        on_progress=None  # Optional callback(report) after each pass
    ) -> Dict[str, Any]:
        """
        Run the validation loop until the gates pass or the fix budget runs out.

        Args:
            request_title: Title of the feature request, for the fix prompt
            max_attempts: How many times the Code Agent may try to fix failures
            gates: Gate names to run
            on_progress: Callback invoked with each ValidationReport

        Returns:
            Dictionary with every report, the fix results and whether the gates passed
        """
        # The budget is the number of fix attempts, so passes = attempts + 1
        budget = self.config.max_fix_attempts if max_attempts is None else max_attempts

        reports: List[ValidationReport] = []
        fixes: List[Any] = []

        for attempt in range(budget + 1):
            # Run every gate
            report = self.run_gates(iteration=attempt + 1, gates=gates)
            reports.append(report)

            # Let the caller render progress as it happens
            if on_progress:
                on_progress(report)

            # Green means done
            if report.passed:
                logger.info(f"All quality gates passed on pass {report.iteration}")
                return {"passed": True, "reports": reports, "fixes": fixes}

            # Out of budget - stop and report what is still failing
            if attempt >= budget:
                failing = ", ".join(gate.name for gate in report.failures)
                logger.error(f"Gates still failing after {budget} fix attempt(s): {failing}")
                return {"passed": False, "reports": reports, "fixes": fixes}

            # Otherwise hand the failures to the Code Agent
            logger.info(f"Sending {len(report.failures)} failing gate(s) to the Code Agent")
            fix_task = self.build_fix_task(report, request_title)
            result = get_agent(AgentRole.CODE).run(
                task=fix_task,
                request_text=f"Fix the failing quality gates for: {request_title}",
            )
            fixes.append(result)

            # An agent that could not run at all will not do better on the next pass
            if not result.success:
                logger.error(f"Code Agent could not attempt a fix: {result.error}")
                return {"passed": False, "reports": reports, "fixes": fixes}

        # Defensive: the loop always returns from inside
        return {"passed": False, "reports": reports, "fixes": fixes}


# Create a global validation loop shared by the pipeline
validation_loop = ValidationLoop()
