"""Test Execution tool - runs the project's test suites and parses the results."""
# Import re to pull pass/fail counts out of runner output
import re
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import the tool primitives
from orchestration.tools.base import CommandResult, Tool, ToolError, run_command, tool_registry
# Import the pipeline configuration
from orchestration.config import pipeline_config
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# pytest prints a summary line such as "3 failed, 12 passed, 1 skipped in 4.21s"
PYTEST_SUMMARY = re.compile(
    r"(?:(?P<failed>\d+) failed)|(?:(?P<passed>\d+) passed)|"
    r"(?:(?P<skipped>\d+) skipped)|(?:(?P<errors>\d+) errors?)"
)
# Playwright prints "5 passed (3.2s)" and "2 failed"
PLAYWRIGHT_SUMMARY = re.compile(
    r"(?:(?P<failed>\d+) failed)|(?:(?P<passed>\d+) passed)|"
    r"(?:(?P<skipped>\d+) skipped)|(?:(?P<flaky>\d+) flaky)"
)


def parse_totals(output: str, runner: str = "pytest") -> Dict[str, int]:
    """
    Extract pass/fail counts from test runner output.

    Args:
        output: Combined stdout and stderr from the runner
        runner: "pytest" or "playwright" - they format summaries differently

    Returns:
        Dictionary of counts; empty when nothing could be parsed
    """
    # Pick the pattern matching the runner
    pattern = PLAYWRIGHT_SUMMARY if runner == "playwright" else PYTEST_SUMMARY

    # Accumulate every count mentioned anywhere in the output
    totals: Dict[str, int] = {}
    for match in pattern.finditer(output or ""):
        for key, value in match.groupdict().items():
            if value is not None:
                totals[key] = totals.get(key, 0) + int(value)
    return totals


def summarise_result(suite: str, result: CommandResult, totals: Dict[str, int]) -> str:
    """Build a one-line summary of a suite run."""
    # A timeout is its own kind of failure and worth naming
    if result.timed_out:
        return f"{suite}: timed out"

    # Prefer the parsed counts, which say more than an exit code
    if totals:
        parts = [f"{count} {name}" for name, count in sorted(totals.items()) if count]
        return f"{suite}: " + ", ".join(parts) if parts else f"{suite}: no tests ran"

    # Fall back to the exit code when the runner output was not parseable
    return f"{suite}: {'passed' if result.ok else f'failed (exit {result.exit_code})'}"


def run_test_suite(suite: str, extra_args: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Run one configured test suite.

    Args:
        suite: Suite name - unit_tests, api_tests, playwright_tests or lint
        extra_args: Extra arguments appended to the configured command

    Returns:
        Dictionary with the outcome, counts and the tail of the output
    """
    # Look up the command the project configured for this suite
    command = pipeline_config.command(suite)

    # An unconfigured suite is skipped rather than failed - many projects have no
    # API or Playwright tests, and that must not block the pipeline
    if not command:
        logger.info(f"Suite '{suite}' has no command configured - skipping")
        return {
            "suite": suite,
            "status": "skipped",
            "summary": f"{suite}: not configured in config/pipeline.json",
            "totals": {},
            "output": "",
        }

    # Append any extra arguments the agent supplied (e.g. a single test file)
    full_command = command + list(extra_args or [])

    # Run it in the workspace under test
    result = run_command(
        full_command,
        cwd=pipeline_config.workspace,
        timeout=pipeline_config.timeout(suite),
    )

    # Parse the counts using the right runner dialect
    runner = "playwright" if "playwright" in " ".join(command) else "pytest"
    totals = parse_totals(result.tail(20000), runner)

    return {
        "suite": suite,
        "status": "passed" if result.ok else "failed",
        "summary": summarise_result(suite, result, totals),
        "totals": totals,
        "exit_code": result.exit_code,
        "timed_out": result.timed_out,
        "output": result.tail(),
    }


def list_test_suites() -> Dict[str, Any]:
    """
    List the test suites this project has configured.

    Returns:
        Dictionary mapping each suite to its command
    """
    # Show every suite, including the ones with no command, so the model can see
    # what exists and what is simply not set up
    return {
        "configured": {
            suite: " ".join(pipeline_config.command(suite))
            for suite in pipeline_config.configured_suites()
        },
        "not_configured": [
            suite for suite in pipeline_config.data["commands"]
            if not pipeline_config.command(suite)
        ],
        "workspace": pipeline_config.workspace,
    }


# Register the Test Execution tools so agents can call them
tool_registry.register_all([
    Tool(
        name="run_test_suite",
        description=(
            "Run one of the project's configured test suites and return the results. "
            "Use this to check whether a change works before proposing it. Suites: "
            "unit_tests, api_tests, playwright_tests, lint. A suite with no configured "
            "command returns status 'skipped' rather than failing."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "suite": {
                    "type": "string",
                    "enum": ["unit_tests", "api_tests", "playwright_tests", "lint"],
                    "description": "Which suite to run",
                },
                "extra_args": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Extra arguments, e.g. a single test file to narrow the run",
                },
            },
            "required": ["suite"],
        },
        handler=run_test_suite,
        layer="Test Execution",
    ),
    Tool(
        name="list_test_suites",
        description=(
            "List which test suites this project has configured and the command behind "
            "each one. Call this before run_test_suite if you are unsure what exists."
        ),
        input_schema={"type": "object", "properties": {}},
        handler=list_test_suites,
        layer="Test Execution",
    ),
])
