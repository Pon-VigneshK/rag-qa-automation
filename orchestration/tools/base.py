"""Tool layer foundations: the tool interface and the registry agents call through."""
# Import json to render structured tool output
import json
# Import subprocess to run the external commands the tools wrap
import subprocess
# Import typing helpers for readable signatures
from typing import Any, Callable, Dict, List, Optional
# Import dataclass for the tool descriptor
from dataclasses import dataclass, field
# Import Path for working directory handling
from pathlib import Path
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)


class ToolError(RuntimeError):
    """Raised when a tool cannot run - misconfiguration, missing binary, timeout."""


@dataclass
class CommandResult:
    """The outcome of running an external command."""

    # The command that ran, for the transcript
    command: List[str]
    # Process exit code (None when the command timed out)
    exit_code: Optional[int]
    # Captured standard output
    stdout: str
    # Captured standard error
    stderr: str
    # Whether the command was killed by the timeout
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        """True when the command exited cleanly."""
        # Only a zero exit code counts as success
        return self.exit_code == 0 and not self.timed_out

    def tail(self, limit: int = 4000) -> str:
        """The end of the combined output, which is where failures are described."""
        # Combine both streams, then keep the tail - stack traces end at the bottom
        combined = "\n".join(part for part in (self.stdout, self.stderr) if part).strip()
        if len(combined) <= limit:
            return combined
        return "…(truncated)…\n" + combined[-limit:]


def run_command(
    command: List[str],  # Command and arguments
    cwd: Optional[str] = None,  # Working directory
    timeout: int = 900,  # Seconds before the command is killed
    env: Optional[Dict[str, str]] = None  # Extra environment variables
) -> CommandResult:
    """
    Run an external command and capture its output.

    Args:
        command: Command and arguments, as a list (never a shell string)
        cwd: Working directory to run in
        timeout: Seconds to wait before killing the command
        env: Extra environment variables merged over the current environment

    Returns:
        CommandResult describing the outcome

    Raises:
        ToolError: When the command binary does not exist
    """
    # Import os here so the module stays importable without it at load time
    import os

    # Merge any extra environment over the inherited one
    merged_env = {**os.environ, **(env or {})}

    logger.info(f"Running: {' '.join(command)}" + (f" (in {cwd})" if cwd else ""))

    try:
        # Never use shell=True: the command is a list, so nothing is re-parsed
        completed = subprocess.run(
            command,
            cwd=cwd,
            env=merged_env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return CommandResult(
            command=command,
            exit_code=completed.returncode,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
        )
    except FileNotFoundError as e:
        # A missing binary is a configuration problem the user must fix
        raise ToolError(
            f"Command '{command[0]}' not found. Install it or correct the tool "
            f"configuration in config/pipeline.json."
        ) from e
    except subprocess.TimeoutExpired as e:
        # Report the timeout with whatever output was produced before the kill
        logger.error(f"Command timed out after {timeout}s: {' '.join(command)}")
        return CommandResult(
            command=command,
            exit_code=None,
            stdout=(e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""),
            stderr=(e.stderr or b"").decode() if isinstance(e.stderr, bytes) else (e.stderr or ""),
            timed_out=True,
        )


@dataclass
class Tool:
    """A capability an agent can invoke, exposed to the model as a Bedrock tool."""

    # Name the model calls, e.g. "run_tests"
    name: str
    # What the tool does and when to use it - the model reads this
    description: str
    # JSON Schema for the arguments
    input_schema: Dict[str, Any]
    # The Python callable that performs the work
    handler: Callable[..., Any]
    # Which layer of the architecture the tool belongs to, for reporting
    layer: str = "tool"

    def to_tool_spec(self) -> Dict[str, Any]:
        """Render this tool as a Bedrock Converse toolSpec."""
        # Bedrock requires an object schema, even when the tool takes no arguments
        schema = dict(self.input_schema or {})
        schema.setdefault("type", "object")
        schema.setdefault("properties", {})
        return {
            "toolSpec": {
                "name": self.name,
                "description": self.description[:1000],
                "inputSchema": {"json": schema},
            }
        }

    def invoke(self, arguments: Dict[str, Any]) -> str:
        """
        Run the tool and render whatever it returns as text.

        Args:
            arguments: Arguments supplied by the model

        Returns:
            The tool output as text
        """
        # Call the handler with the model's arguments
        result = self.handler(**(arguments or {}))

        # Strings pass through; anything structured is rendered as JSON so the
        # model sees stable, parseable output
        if isinstance(result, str):
            return result
        return json.dumps(result, indent=2, default=str)


class ToolRegistry:
    """Holds the tools available to the pipeline and hands out scoped subsets."""

    def __init__(self):
        """Create an empty registry."""
        # Tools keyed by name
        self._tools: Dict[str, Tool] = {}

    def register(self, tool: Tool):
        """
        Add a tool to the registry.

        Args:
            tool: The tool to register
        """
        # A duplicate name would silently shadow an existing capability
        if tool.name in self._tools:
            logger.warning(f"Tool '{tool.name}' is already registered - replacing it")
        self._tools[tool.name] = tool
        logger.debug(f"Registered tool: {tool.name}")

    def register_all(self, tools: List[Tool]):
        """Register several tools at once."""
        # Convenience wrapper used by the tool modules at import time
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> Tool:
        """
        Look up a tool by name.

        Args:
            name: Tool name

        Returns:
            The tool

        Raises:
            ToolError: When no such tool is registered
        """
        # Name the known tools so a typo is easy to spot
        if name not in self._tools:
            raise ToolError(
                f"Unknown tool '{name}'. Registered tools: {', '.join(sorted(self._tools))}"
            )
        return self._tools[name]

    def names(self) -> List[str]:
        """Every registered tool name, sorted."""
        return sorted(self._tools)

    def subset(self, names: Optional[List[str]] = None) -> List[Tool]:
        """
        Resolve a list of tool names to tools, ignoring unknown names.

        Args:
            names: Tool names, or None for every tool

        Returns:
            The matching tools
        """
        # None means "everything this pipeline knows how to do"
        if names is None:
            return [self._tools[name] for name in self.names()]

        tools = []
        for name in names:
            # An agent asking for a tool that is not configured is worth a warning,
            # but must not stop the run - the agent can work without it
            if name in self._tools:
                tools.append(self._tools[name])
            else:
                logger.warning(f"Tool '{name}' is not registered - skipping it")
        return tools

    def to_tool_config(self, names: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
        """
        Build a Bedrock Converse toolConfig for the named tools.

        Args:
            names: Tool names to expose, or None for every tool

        Returns:
            A toolConfig dictionary, or None when nothing would be exposed
        """
        # Resolve the requested tools
        tools = self.subset(names)
        # Converse rejects an empty tool list
        if not tools:
            return None
        return {"tools": [tool.to_tool_spec() for tool in tools]}

    def describe(self) -> List[Dict[str, str]]:
        """Describe every tool for the UI."""
        # One row per tool, sorted for a stable display
        return [
            {"name": tool.name, "layer": tool.layer, "description": tool.description}
            for tool in (self._tools[name] for name in self.names())
        ]


# The registry every tool module registers into and the agents read from
tool_registry = ToolRegistry()
