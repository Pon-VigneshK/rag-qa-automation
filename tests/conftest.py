"""Shared fixtures for the QE AI Assistant test suite.

No test in this suite calls AWS. The Bedrock runtime is replaced by a scripted stub,
so the tests exercise request shaping, the tool loop and the pipeline flow without
spending money or needing credentials.
"""
# Import os to redirect the vector store before the settings module is imported
import os
# Import sys to make the project importable
import sys
# Import json to build stub responses
import json
# Import io for the embedding response body
import io
# Import subprocess to build git workspaces
import subprocess
# Import Path for path handling
from pathlib import Path
# Import pytest for the fixtures
import pytest

# Keep test runs out of the real vector store and away from MCP servers.
# This must happen before config.settings is imported anywhere.
os.environ.setdefault("CHROMA_PERSIST_DIR", "/tmp/qe-ai-tests-chroma")
os.environ.setdefault("MCP_ENABLED", "false")

# Make the project importable when pytest is run from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def text_turn(text: str) -> dict:
    """Build a Converse response that ends the turn with text."""
    # The shape bedrock-runtime returns for a completed turn
    return {
        "stopReason": "end_turn",
        "output": {"message": {"role": "assistant", "content": [{"text": text}]}},
    }


def tool_turn(tool_use_id: str, name: str, arguments: dict) -> dict:
    """Build a Converse response that requests a tool call."""
    # The shape bedrock-runtime returns when the model wants a tool
    return {
        "stopReason": "tool_use",
        "output": {"message": {"role": "assistant", "content": [
            {"text": f"Calling {name}."},
            {"toolUse": {"toolUseId": tool_use_id, "name": name, "input": arguments}},
        ]}},
    }


class ScriptedRuntime:
    """A stand-in for the bedrock-runtime client.

    Responses are chosen by a router callable that receives the system prompt and the
    request, so a test can answer differently per agent.
    """

    def __init__(self, router=None, script=None):
        """
        Args:
            router: Callable taking (system_prompt, request_kwargs) and returning a response
            script: A list of responses returned in order, used when no router is given
        """
        # Either a router or a fixed script drives the responses
        self.router = router
        self.script = list(script or [])
        # Every request is recorded so tests can assert on request shaping
        self.requests = []

    def converse(self, **kwargs):
        """Answer a Converse call."""
        # Record a deep copy - the agent keeps mutating the same messages list
        import copy
        self.requests.append(copy.deepcopy(kwargs))

        # The router sees the system prompt, which identifies the caller
        if self.router:
            system = (kwargs.get("system") or [{}])[0].get("text", "")
            return self.router(system, kwargs)

        # Otherwise play the script in order
        if self.script:
            return self.script.pop(0)

        return text_turn("ok")

    def converse_stream(self, **kwargs):
        """Answer a streaming Converse call with two text deltas."""
        self.requests.append(kwargs)
        return {"stream": [
            {"contentBlockDelta": {"delta": {"text": "hel"}}},
            {"contentBlockDelta": {"delta": {"text": "lo"}}},
            {"messageStop": {"stopReason": "end_turn"}},
        ]}

    def invoke_model(self, **kwargs):
        """Answer an embedding call with a fixed-size vector."""
        self.requests.append(kwargs)
        return {"body": io.BytesIO(json.dumps({"embedding": [0.01] * 1024}).encode())}


@pytest.fixture
def scripted_runtime(monkeypatch):
    """Install a ScriptedRuntime on the shared Bedrock client.

    Returns a factory so a test can supply its own router or script.
    """
    # Import here so the environment overrides above are already in place
    from core.bedrock_client import bedrock_client

    created = {}

    def install(router=None, script=None):
        """Install and return the stub runtime."""
        runtime = ScriptedRuntime(router=router, script=script)
        # Replace the lazily created client with the stub
        monkeypatch.setattr(bedrock_client, "_runtime", runtime)
        created["runtime"] = runtime
        return runtime

    yield install

    # Drop the stub so the next test starts clean
    monkeypatch.setattr(bedrock_client, "_runtime", None)


@pytest.fixture
def git_workspace(tmp_path):
    """A throwaway git repository the tool layer can operate on.

    Returns a factory taking {relative_path: content} and returning the repo path.
    """
    def build(files: dict) -> Path:
        """Create the repository with the given files committed."""
        workspace = tmp_path / "workspace"
        workspace.mkdir(exist_ok=True)

        # Write every requested file
        for relative, content in files.items():
            path = workspace / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        # Make it a git repository so the diff and PR tools work
        for command in (
            ["git", "init", "-q"],
            ["git", "config", "user.email", "test@example.com"],
            ["git", "config", "user.name", "Test"],
            ["git", "add", "-A"],
            ["git", "commit", "-qm", "initial"],
        ):
            subprocess.run(command, cwd=workspace, check=True, capture_output=True)

        return workspace

    return build


@pytest.fixture
def configured_pipeline(git_workspace, monkeypatch):
    """Point the shared pipeline configuration at a throwaway workspace.

    Returns a factory taking the workspace files and any configuration overrides.
    """
    import orchestration.config as config_module

    def configure(files: dict, **overrides):
        """Build the workspace and apply the configuration."""
        workspace = git_workspace(files)

        # A configuration that runs this interpreter's pytest against the workspace
        data = {
            "workspace": str(workspace),
            "commands": {
                "unit_tests": [sys.executable, "-m", "pytest", "-q"],
                "api_tests": [],
                "playwright_tests": [],
                "lint": [],
            },
            "quality_gates": ["unit_tests"],
            "max_fix_attempts": 1,
            "artifacts_dir": str(workspace / ".pipeline"),
            "api_base_url": "",
        }
        data.update(overrides)

        # Snapshot the live configuration so it can be restored afterwards
        original = json.loads(json.dumps(config_module.pipeline_config.data, default=str))
        config_module.pipeline_config.data.update(data)
        monkeypatch.setattr(
            config_module.pipeline_config, "data",
            config_module.pipeline_config.data, raising=False,
        )

        # Restore the original configuration when the test finishes
        def restore():
            config_module.pipeline_config.data.clear()
            config_module.pipeline_config.data.update(original)

        monkeypatch._qe_restore = restore
        return workspace

    yield configure

    # Put the shared configuration back for the next test
    restore = getattr(monkeypatch, "_qe_restore", None)
    if restore:
        restore()
