"""Pull Request Review tool - reads the working diff and prepares a pull request.

The pipeline never pushes or merges. It produces a branch or a patch plus a written
description, and stops for the engineer review step in the architecture.
"""
# Import re for branch name slugs
import re
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import Path for artifact writing
from pathlib import Path
# Import datetime for branch naming
from datetime import datetime
# Import the tool primitives
from orchestration.tools.base import Tool, ToolError, run_command, tool_registry
# Import the pipeline configuration
from orchestration.config import pipeline_config
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)


def _git(args: List[str], timeout: int = 120) -> str:
    """
    Run a git command in the workspace and return its output.

    Args:
        args: Git arguments, without the leading "git"
        timeout: Seconds before the command is killed

    Returns:
        Standard output

    Raises:
        ToolError: When git fails
    """
    # Run git against the workspace under test
    result = run_command(["git"] + args, cwd=pipeline_config.workspace, timeout=timeout)

    # Surface git's own error message, which is usually the actionable part
    if not result.ok:
        raise ToolError(f"git {' '.join(args)} failed: {result.stderr.strip() or result.stdout.strip()}")

    return result.stdout


def get_changes(staged_only: bool = False, max_chars: int = 20000) -> Dict[str, Any]:
    """
    Read the current diff in the workspace.

    Args:
        staged_only: Only include staged changes
        max_chars: Maximum characters of diff to return

    Returns:
        Dictionary with the changed files, the diff and whether it was truncated
    """
    # Short status first - it names the files without the diff body
    status = _git(["status", "--porcelain"])

    # Then the diff itself
    diff_args = ["diff"] + (["--cached"] if staged_only else ["HEAD"])
    try:
        diff = _git(diff_args)
    except ToolError:
        # A repository with no commits yet has no HEAD to diff against
        diff = _git(["diff"])

    # Parse the status into a file list
    files = []
    for line in status.splitlines():
        if line.strip():
            state, _, path = line.partition(" ")
            files.append({"state": line[:2].strip(), "path": line[3:].strip()})

    # Trim very large diffs so one call cannot fill the model's context
    truncated = len(diff) > max_chars

    return {
        "files": files,
        "file_count": len(files),
        "diff": diff[:max_chars] + ("\n…(diff truncated)…" if truncated else ""),
        "truncated": truncated,
        "clean": not files,
    }


def write_artifact(path: str, content: str) -> Dict[str, Any]:
    """
    Write a generated file into the workspace.

    Args:
        path: Path relative to the workspace
        content: File content

    Returns:
        Dictionary describing what was written

    Raises:
        ToolError: When the path escapes the workspace
    """
    # Resolve both sides so a path like ../../etc/passwd cannot escape
    workspace = Path(pipeline_config.workspace).resolve()
    target = (workspace / path).resolve()

    # Refuse to write outside the workspace
    if workspace not in target.parents and target != workspace:
        raise ToolError(f"Refusing to write outside the workspace: {path}")

    # Create the parent directories and write the file
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    logger.info(f"Wrote {target} ({len(content)} chars)")

    return {"path": str(target.relative_to(workspace)), "bytes": len(content.encode("utf-8"))}


def read_file(path: str, max_chars: int = 20000) -> Dict[str, Any]:
    """
    Read a file from the workspace.

    Args:
        path: Path relative to the workspace
        max_chars: Maximum characters to return

    Returns:
        Dictionary with the file content
    """
    # Resolve inside the workspace, same containment rule as writing
    workspace = Path(pipeline_config.workspace).resolve()
    target = (workspace / path).resolve()

    if workspace not in target.parents and target != workspace:
        raise ToolError(f"Refusing to read outside the workspace: {path}")

    # A missing file is a result, not a crash - the agent may be checking existence
    if not target.exists():
        return {"path": path, "exists": False, "content": ""}

    content = target.read_text(encoding="utf-8", errors="replace")

    return {
        "path": path,
        "exists": True,
        "content": content[:max_chars],
        "truncated": len(content) > max_chars,
    }


def prepare_pull_request(
    title: str,  # Pull request title
    description: str,  # Pull request body
    branch: Optional[str] = None  # Branch name to create in branch mode
) -> Dict[str, Any]:
    """
    Package the current changes as a pull request for a human to open.

    In "patch" mode this writes a .patch file and a description alongside it. In
    "branch" mode it additionally creates a local branch and commits the changes.
    Nothing is ever pushed or merged - the engineer review step owns that.

    Args:
        title: Pull request title
        description: Pull request body
        branch: Branch name (generated from the title when omitted)

    Returns:
        Dictionary describing the artifacts produced
    """
    # Read the configured behaviour
    config = pipeline_config.pull_request
    mode = config.get("mode", "patch")

    # Nothing to package when the tree is clean
    changes = get_changes()
    if changes["clean"]:
        return {
            "created": False,
            "reason": "no changes in the workspace to package",
        }

    # Build a branch name from the title when none was supplied
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    prefix = config.get("branch_prefix", "ai/qe-")
    # Slugify the title: non-alphanumerics become single dashes
    slug = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", title.lower())).strip("-")
    # Drop a leading marker the title already carries, so branches do not read "qe-qe-"
    marker = prefix.rstrip("-").split("/")[-1]
    if marker and slug.startswith(f"{marker}-"):
        slug = slug[len(marker) + 1 :]
    branch_name = branch or f"{prefix}{slug[:40].strip('-')}-{stamp}"

    # Write the patch and description into the artifacts directory
    artifacts_dir = pipeline_config.artifacts_dir / "pull_requests"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    patch_path = artifacts_dir / f"{branch_name.replace('/', '-')}.patch"
    body_path = artifacts_dir / f"{branch_name.replace('/', '-')}.md"

    # Capture the full diff for the patch file, not the trimmed one
    full_diff = _git(["diff", "HEAD"])
    patch_path.write_text(full_diff, encoding="utf-8")
    body_path.write_text(f"# {title}\n\n{description}\n", encoding="utf-8")

    result = {
        "created": True,
        "mode": mode,
        "title": title,
        "branch": branch_name,
        "base_branch": config.get("base_branch", "main"),
        "patch_file": str(patch_path),
        "description_file": str(body_path),
        "changed_files": [entry["path"] for entry in changes["files"]],
    }

    # Branch mode also commits locally so the engineer can push it as-is
    if mode == "branch":
        try:
            _git(["checkout", "-b", branch_name])
            _git(["add", "-A"])
            _git(["commit", "-m", title, "-m", description])
            result["committed"] = True
            logger.info(f"Committed changes on branch {branch_name}")
        except ToolError as e:
            # Fall back to the patch, which is already written
            result["committed"] = False
            result["commit_error"] = str(e)
            logger.error(f"Could not commit on {branch_name}: {e}")

    return result


# Register the pull request and workspace tools
tool_registry.register_all([
    Tool(
        name="get_changes",
        description=(
            "Read the current diff in the workspace: which files changed and the diff "
            "body. Use this before reviewing or describing a change."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "staged_only": {"type": "boolean", "description": "Only include staged changes"},
            },
        },
        handler=get_changes,
        layer="Pull Request Review",
    ),
    Tool(
        name="read_file",
        description=(
            "Read a file from the workspace. Use this to see existing code, tests or "
            "configuration before changing it, so your change matches what is there."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path relative to the workspace"},
            },
            "required": ["path"],
        },
        handler=read_file,
        layer="Pull Request Review",
    ),
    Tool(
        name="write_artifact",
        description=(
            "Write a file into the workspace - a new test, a fixture, a page object. "
            "Paths are relative to the workspace and cannot escape it. Read the file "
            "first if you are modifying rather than creating it."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path relative to the workspace"},
                "content": {"type": "string", "description": "Full file content"},
            },
            "required": ["path", "content"],
        },
        handler=write_artifact,
        layer="Pull Request Review",
    ),
])
