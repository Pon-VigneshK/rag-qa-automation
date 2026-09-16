"""Playwright tool - drives the browser end-to-end suite."""
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import Path to inspect the test directory
from pathlib import Path
# Import the tool primitives
from orchestration.tools.base import Tool, run_command, tool_registry
# Import the pipeline configuration
from orchestration.config import pipeline_config
# Import the test execution helpers so parsing stays in one place
from orchestration.tools.test_execution import parse_totals
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)


def run_playwright(
    grep: Optional[str] = None,  # Only run tests whose title matches this
    spec: Optional[str] = None,  # Only run this spec file
    headed: bool = False  # Run with a visible browser
) -> Dict[str, Any]:
    """
    Run the Playwright suite, optionally narrowed to one spec or title pattern.

    Args:
        grep: Title pattern to filter tests by
        spec: Spec file to run
        headed: Whether to run with a visible browser

    Returns:
        Dictionary with the outcome, counts and the tail of the output
    """
    # The project supplies the base command, e.g. ["npx", "playwright", "test"]
    command = pipeline_config.command("playwright_tests")

    # Without a configured command there is nothing to run
    if not command:
        return {
            "status": "skipped",
            "summary": "playwright_tests is not configured in config/pipeline.json",
            "totals": {},
            "output": "",
        }

    # Narrow the run when the agent asked for a subset
    if spec:
        command = command + [spec]
    if grep:
        command = command + ["--grep", grep]
    if headed:
        command = command + ["--headed"]

    # Run it in the workspace under test
    result = run_command(
        command,
        cwd=pipeline_config.workspace,
        timeout=pipeline_config.timeout("playwright_tests"),
    )
    totals = parse_totals(result.tail(20000), runner="playwright")

    return {
        "status": "passed" if result.ok else "failed",
        "summary": f"playwright: {totals or ('passed' if result.ok else 'failed')}",
        "totals": totals,
        "exit_code": result.exit_code,
        "timed_out": result.timed_out,
        "output": result.tail(),
    }


def list_playwright_specs(directory: Optional[str] = None) -> Dict[str, Any]:
    """
    List the Playwright spec files in the project.

    Args:
        directory: Directory to search (defaults to the workspace)

    Returns:
        Dictionary with the spec paths found
    """
    # Search the workspace unless the caller narrowed it
    root = Path(directory or pipeline_config.workspace)

    # A missing directory is reported rather than raised
    if not root.exists():
        return {"directory": str(root), "specs": [], "error": "directory not found"}

    # Playwright specs are conventionally *.spec.ts / *.spec.js
    specs = sorted(
        str(path.relative_to(root))
        for pattern in ("**/*.spec.ts", "**/*.spec.js", "**/*.spec.mjs")
        for path in root.glob(pattern)
        if "node_modules" not in path.parts
    )

    return {"directory": str(root), "specs": specs, "count": len(specs)}


# Register the Playwright tools
tool_registry.register_all([
    Tool(
        name="run_playwright",
        description=(
            "Run the Playwright end-to-end suite, optionally narrowed to one spec file "
            "or a title pattern. Use the narrowed form while iterating on a single "
            "failing test - it is far faster than the whole suite."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "grep": {"type": "string", "description": "Only run tests whose title matches this"},
                "spec": {"type": "string", "description": "Spec file to run, relative to the workspace"},
                "headed": {"type": "boolean", "description": "Run with a visible browser"},
            },
        },
        handler=run_playwright,
        layer="Playwright",
    ),
    Tool(
        name="list_playwright_specs",
        description=(
            "List the Playwright spec files in the project. Use this to find the right "
            "spec before running or extending it, and to match existing conventions."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Directory to search"},
            },
        },
        handler=list_playwright_specs,
        layer="Playwright",
    ),
])
