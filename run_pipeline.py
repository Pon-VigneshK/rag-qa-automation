"""Command line entry point for the QE AI pipeline.

    python run_pipeline.py --title "Patient search by MRN" \
        --description "As a clinician I can search patients by MRN..." \
        --ticket EHR-1423

    python run_pipeline.py --from-file story.md --design-only
"""
# Import argparse for the command line interface
import argparse
# Import json to print machine readable output
import json
# Import sys for exit codes and path setup
import sys
# Import Path for reading story files
from pathlib import Path

# Make the project importable when run as a script
sys.path.insert(0, str(Path(__file__).parent))

# Import the pipeline and its data model
from orchestration.pipeline import QEPipeline  # noqa: E402
from orchestration.models import FeatureRequest  # noqa: E402
from orchestration.config import PipelineConfig  # noqa: E402
# Import the logger factory
from utils.logger import get_logger  # noqa: E402

# Get a logger for this module
logger = get_logger(__name__)


def load_request(args) -> FeatureRequest:
    """
    Build the feature request from the command line arguments.

    Args:
        args: Parsed arguments

    Returns:
        The feature request
    """
    # A story file supplies the description, and its first heading the title
    if args.from_file:
        path = Path(args.from_file)
        if not path.exists():
            raise SystemExit(f"No such file: {path}")

        text = path.read_text(encoding="utf-8")
        # Use the first markdown heading or the first line as the title
        first_line = next((line for line in text.splitlines() if line.strip()), path.stem)
        title = args.title or first_line.lstrip("# ").strip()
        description = text
    else:
        title = args.title
        description = args.description or ""

    return FeatureRequest(
        title=title,
        description=description,
        ticket_key=args.ticket,
        labels=args.label or [],
        target_paths=args.path or [],
    )


def print_event(name: str, payload: dict):
    """Render pipeline progress as it happens."""
    # Map each event to a readable one-liner
    if name == "run_started":
        print(f"\n▶ Run {payload['run_id']}: {payload['title']}")
    elif name == "plan_ready":
        print(f"\n📋 Plan: {payload['tasks']} task(s)")
        if payload.get("rationale"):
            print(f"   {payload['rationale']}")
    elif name == "task_started":
        print(f"\n🤖 {payload['agent']}: {payload['description'][:100]}")
    elif name == "task_completed":
        extra = f", wrote {len(payload['artifacts'])} file(s)" if payload["artifacts"] else ""
        print(f"   ✅ done ({payload['tool_calls']} tool call(s){extra})")
    elif name == "task_failed":
        print(f"   ❌ failed: {payload['error']}")
    elif name == "task_skipped":
        print(f"   ⏭️  {payload['task_id']} skipped - dependency did not complete")
    elif name == "validation_started":
        print(f"\n🔁 Validation loop: {', '.join(payload['gates'])}")
    elif name == "validation_pass":
        status = "PASSED" if payload["passed"] else "FAILED"
        print(f"   pass {payload['iteration']}: {status}")
        for gate in payload["gates"]:
            icon = {"passed": "✅", "failed": "❌", "skipped": "⏭️", "error": "⚠️"}.get(gate["status"], "•")
            print(f"      {icon} {gate['summary']}")
    elif name == "gates_passed":
        print(f"\n✅ All quality gates passed after {payload['passes']} pass(es)")
    elif name == "gates_failed":
        print(f"\n❌ Quality gates failed: {', '.join(payload['failing'])}")
    elif name == "pull_request":
        if payload.get("created"):
            print(f"\n📦 Pull request prepared on branch {payload['branch']}")
            print(f"   patch:       {payload['patch_file']}")
            print(f"   description: {payload['description_file']}")
        else:
            print(f"\n📦 No pull request: {payload.get('reason') or payload.get('error')}")
    elif name == "run_failed":
        print(f"\n❌ Run failed during {payload['stage']}: {payload['error']}")


def main():
    """Command line entry point."""
    parser = argparse.ArgumentParser(
        description="Run a feature request through the QE AI pipeline."
    )
    parser.add_argument("--title", help="Feature or story title")
    parser.add_argument("--description", help="Feature description and acceptance criteria")
    parser.add_argument("--from-file", help="Read the story from a file (markdown or text)")
    parser.add_argument("--ticket", help="Jira key, e.g. EHR-1423")
    parser.add_argument("--label", action="append", help="Label to steer planning (repeatable)")
    parser.add_argument("--path", action="append", help="Path the change likely touches (repeatable)")
    parser.add_argument("--config", help="Path to a pipeline config file")
    parser.add_argument(
        "--design-only",
        action="store_true",
        help="Run planning and the agents, but skip the validation loop and pull request",
    )
    parser.add_argument(
        "--no-pr",
        action="store_true",
        help="Run validation but do not package a pull request",
    )
    parser.add_argument("--json", action="store_true", help="Print the run record as JSON")
    args = parser.parse_args()

    # A request needs either a title or a story file
    if not args.title and not args.from_file:
        parser.error("provide --title (with --description) or --from-file")

    # Build the request and the pipeline
    request = load_request(args)
    pipeline = QEPipeline(PipelineConfig(args.config) if args.config else None)

    # Run it, printing progress unless JSON output was requested
    run = pipeline.run(
        request,
        skip_validation=args.design_only,
        create_pull_request=not (args.no_pr or args.design_only),
        on_event=None if args.json else print_event,
    )

    # Emit the full record when asked
    if args.json:
        print(json.dumps(run.to_dict(), indent=2, default=str))
    else:
        print(f"\n{'=' * 60}")
        print(f"Run {run.id} finished at stage: {run.stage.value}")
        if run.errors:
            print("\nProblems:")
            for error in run.errors:
                print(f"  - {error}")

    # A run that did not reach human review is a failure for CI purposes
    return 0 if run.succeeded else 1


# Allow running this module directly
if __name__ == "__main__":
    sys.exit(main())
