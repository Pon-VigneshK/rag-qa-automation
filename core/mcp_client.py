"""Model Context Protocol (MCP) client for connecting the QE assistant to tool servers."""
# Import asyncio because the MCP SDK is async while Streamlit and the services are sync
import asyncio
# Import json to read the MCP server configuration file
import json
# Import os to expand environment variables referenced in the configuration
import os
# Import re to sanitise tool names for the Bedrock Converse API
import re
# Import threading to host the asyncio event loop in the background
import threading
# Import contextlib helpers to keep several server connections open at once
from contextlib import AsyncExitStack
# Import dataclass for the small tool descriptor
from dataclasses import dataclass, field
# Import Path for configuration file handling
from pathlib import Path
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import application settings
from config.settings import settings
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# Separator used to namespace a tool by its server, e.g. mysql__list_tables
TOOL_SEPARATOR = "__"


@dataclass
class MCPTool:
    """A single tool exposed by a connected MCP server."""

    # Fully qualified name used when talking to the model (server__tool)
    qualified_name: str
    # The name the originating server knows this tool by
    tool_name: str
    # The server that owns the tool
    server: str
    # Human readable description shown to the model and in the UI
    description: str
    # JSON Schema describing the tool arguments
    input_schema: Dict[str, Any] = field(default_factory=dict)


class MCPManager:
    """Connects to MCP servers and exposes their tools to Bedrock.

    The MCP Python SDK is asynchronous and its transports must be opened and closed
    from the same task, so a dedicated background thread owns an event loop and one
    long-lived task per server. Synchronous callers (Streamlit pages, services) use
    the blocking helpers, which hand work to that loop and wait for the result.
    """

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize the manager without connecting to anything.

        Args:
            config_path: Path to the MCP servers JSON file (defaults to settings)
        """
        # Resolve where the server definitions live
        self.config_path = Path(config_path or settings.mcp_config_path)
        # Background event loop and the thread that runs it
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        # Event used to tell every server task to shut down
        self._shutdown: Optional[asyncio.Event] = None
        # Live ClientSession objects keyed by server name
        self._sessions: Dict[str, Any] = {}
        # Discovered tools keyed by their qualified name
        self._tools: Dict[str, MCPTool] = {}
        # Connection errors keyed by server name, surfaced in the status page
        self._errors: Dict[str, str] = {}
        # Guard so two threads cannot start the manager at the same time
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------
    def load_config(self) -> Dict[str, Dict[str, Any]]:
        """
        Read the MCP server definitions from disk.

        Returns:
            Mapping of server name to its configuration
        """
        # A missing file simply means no servers are configured
        if not self.config_path.exists():
            logger.warning(f"MCP config not found at {self.config_path}")
            return {}

        try:
            # Parse the configuration file
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            logger.error(f"Could not read MCP config {self.config_path}: {e}")
            return {}

        # The file follows the same "mcpServers" shape used by MCP desktop clients
        servers = raw.get("mcpServers", {})
        # Keep only the servers that are not explicitly disabled
        return {
            name: config
            for name, config in servers.items()
            if config.get("enabled", True)
        }

    @staticmethod
    def _expand(value: Any) -> Any:
        """Expand ${ENV_VAR} references so secrets stay out of the config file."""
        # Only strings can contain environment variable references
        if isinstance(value, str):
            return os.path.expandvars(value)
        # Recurse into lists so command arguments are expanded too
        if isinstance(value, list):
            return [MCPManager._expand(item) for item in value]
        # Recurse into dictionaries so env blocks are expanded
        if isinstance(value, dict):
            return {key: MCPManager._expand(item) for key, item in value.items()}
        return value

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    @property
    def connected(self) -> bool:
        """True when at least one MCP server is connected."""
        # The manager is useful only once a session exists
        return bool(self._sessions)

    def start(self, timeout: Optional[int] = None) -> Dict[str, Any]:
        """
        Connect to every enabled MCP server.

        Args:
            timeout: Seconds to wait for each server to finish its handshake

        Returns:
            Status dictionary describing the connection attempt
        """
        # Only one caller may drive the startup sequence
        with self._lock:
            # Starting twice is a no-op so Streamlit reruns stay cheap
            if self._thread and self._thread.is_alive():
                return self.status()

            # Respect the master switch
            if not settings.mcp_enabled:
                logger.info("MCP is disabled (set MCP_ENABLED=true to enable it)")
                return {"enabled": False, "servers": {}, "tools": []}

            # Read the server definitions
            servers = self.load_config()
            if not servers:
                logger.warning("MCP is enabled but no servers are configured")
                return {"enabled": True, "servers": {}, "tools": []}

            # Reset any state left over from a previous run
            self._sessions.clear()
            self._tools.clear()
            self._errors.clear()

            # Create the event loop that will own every MCP connection
            self._loop = asyncio.new_event_loop()
            # Run it on a daemon thread so it never blocks interpreter shutdown
            self._thread = threading.Thread(
                target=self._run_loop, name="mcp-client-loop", daemon=True
            )
            self._thread.start()

            # Create the shutdown event on the loop thread
            self._shutdown = asyncio.run_coroutine_threadsafe(
                self._make_event(), self._loop
            ).result(timeout=10)

            # Start one long-lived task per server and wait for each handshake
            wait_seconds = timeout or settings.mcp_tool_timeout
            for name, config in servers.items():
                self._connect_server(name, self._expand(config), wait_seconds)

            return self.status()

    async def _make_event(self) -> asyncio.Event:
        """Create an asyncio.Event bound to the background loop."""
        # Events must be created on the loop that awaits them
        return asyncio.Event()

    def _run_loop(self):
        """Thread entry point that runs the background event loop forever."""
        # Bind the loop to this thread and keep it running until stop() is called
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _connect_server(self, name: str, config: Dict[str, Any], timeout: int):
        """Start the connection task for one server and wait for it to be ready."""
        # The task signals readiness (or failure) through this future
        ready: "asyncio.Future[None]" = asyncio.run_coroutine_threadsafe(
            self._make_future(), self._loop
        ).result(timeout=10)

        # Launch the long-lived connection task
        asyncio.run_coroutine_threadsafe(
            self._serve(name, config, ready), self._loop
        )

        try:
            # Block until the server has initialised and listed its tools
            asyncio.run_coroutine_threadsafe(
                self._await_future(ready, timeout), self._loop
            ).result(timeout=timeout + 5)
            logger.info(f"Connected to MCP server '{name}'")
        except Exception as e:
            # Record the failure but keep any other servers usable
            detail = self._errors.get(name) or self._describe_error(e)
            self._errors[name] = detail
            logger.error(f"Could not connect to MCP server '{name}': {detail}")

    async def _make_future(self) -> "asyncio.Future[None]":
        """Create a future bound to the background loop."""
        # Futures, like events, must belong to the awaiting loop
        return asyncio.get_running_loop().create_future()

    @staticmethod
    async def _await_future(future: "asyncio.Future[None]", timeout: int):
        """Await a future with a timeout, on the background loop."""
        # asyncio.wait_for propagates whatever exception the task set on the future
        await asyncio.wait_for(future, timeout=timeout)

    @staticmethod
    def _tool_schema(tool: Any) -> Dict[str, Any]:
        """Read a tool's JSON Schema across MCP SDK generations."""
        # The field is input_schema on MCP SDK 2.x and inputSchema on 1.x
        schema = getattr(tool, "input_schema", None)
        if schema is None:
            schema = getattr(tool, "inputSchema", None)
        # Copy so callers can add defaults without mutating the SDK's model
        return dict(schema) if schema else {}

    @staticmethod
    def _describe_error(error: BaseException) -> str:
        """Render an exception, unwrapping the task-group groups anyio raises."""
        # anyio wraps transport failures in an ExceptionGroup whose own message
        # ("unhandled errors in a TaskGroup") says nothing useful, so dig out the
        # leaf exceptions and report those instead.
        leaves = []
        stack = [error]
        while stack:
            current = stack.pop()
            nested = getattr(current, "exceptions", None)
            if nested:
                stack.extend(nested)
            else:
                leaves.append(f"{type(current).__name__}: {current}")
        return " | ".join(leaves) or f"{type(error).__name__}: {error}"

    @staticmethod
    def _http_transport(url: str, headers: Optional[Dict[str, str]] = None):
        """Open a streamable HTTP transport across MCP SDK 1.x and 2.x."""
        try:
            # MCP SDK 2.x: renamed function that takes a pre-built HTTP client
            from mcp.client.streamable_http import (
                create_mcp_http_client,
                streamable_http_client,
            )

            return streamable_http_client(
                url, http_client=create_mcp_http_client(headers=headers)
            )
        except ImportError:
            # MCP SDK 1.x: original name, headers passed directly
            from mcp.client.streamable_http import streamablehttp_client

            return streamablehttp_client(url, headers=headers)

    async def _serve(self, name: str, config: Dict[str, Any], ready: "asyncio.Future[None]"):
        """
        Own one MCP connection for its whole lifetime.

        The transport and session context managers are entered and exited inside this
        single task, which is what the MCP SDK's cancellation scopes require.
        """
        try:
            # Import inside the task so a missing SDK only breaks MCP, not the app
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client

            # Keep the transport and the session open together
            async with AsyncExitStack() as stack:
                # Pick the transport named in the configuration (stdio by default)
                transport = config.get("transport", "stdio")

                if transport == "stdio":
                    # Local servers are launched as a child process
                    params = StdioServerParameters(
                        command=config["command"],
                        args=config.get("args", []),
                        env={**os.environ, **config.get("env", {})},
                        cwd=config.get("cwd"),
                    )
                    read, write = await stack.enter_async_context(stdio_client(params))
                elif transport in ("http", "streamable-http"):
                    # Remote servers speak streamable HTTP. The transport was renamed
                    # and its signature changed in MCP SDK 2.0, so support both.
                    streams = await stack.enter_async_context(
                        self._http_transport(config["url"], config.get("headers"))
                    )
                    # SDK 1.x yields (read, write, get_session_id); 2.x yields (read, write)
                    read, write = streams[0], streams[1]
                else:
                    raise ValueError(f"Unsupported MCP transport '{transport}'")

                # Open the protocol session over the transport
                session = await stack.enter_async_context(ClientSession(read, write))
                # Perform the MCP handshake
                await session.initialize()
                # Ask the server which tools it offers
                listed = await session.list_tools()

                # Register the session and its tools
                self._sessions[name] = session
                for tool in listed.tools:
                    qualified = self._qualify(name, tool.name)
                    self._tools[qualified] = MCPTool(
                        qualified_name=qualified,
                        tool_name=tool.name,
                        server=name,
                        description=tool.description or f"{tool.name} on {name}",
                        input_schema=self._tool_schema(tool),
                    )

                logger.info(
                    f"MCP server '{name}' exposed {len(listed.tools)} tool(s): "
                    f"{', '.join(tool.name for tool in listed.tools)}"
                )
                # Tell start() the handshake succeeded
                if not ready.done():
                    ready.set_result(None)

                # Hold the connection open until the manager is stopped
                await self._shutdown.wait()
        except BaseException as e:
            # Report the failure to whoever is waiting on the handshake
            detail = self._describe_error(e)
            logger.error(f"MCP server '{name}' stopped: {detail}")
            self._errors[name] = detail
            if not ready.done():
                ready.set_exception(RuntimeError(detail))
            # Never swallow cancellation - the loop needs to see it
            if isinstance(e, (asyncio.CancelledError, KeyboardInterrupt, SystemExit)):
                raise
        finally:
            # Drop the session and its tools so the UI stops advertising them
            self._sessions.pop(name, None)
            for qualified in [
                key for key, tool in self._tools.items() if tool.server == name
            ]:
                self._tools.pop(qualified, None)

    def stop(self):
        """Disconnect from every MCP server and stop the background loop."""
        # Nothing to do when the manager never started
        with self._lock:
            if not self._loop:
                return

            # Ask every server task to leave its context managers
            if self._shutdown:
                self._loop.call_soon_threadsafe(self._shutdown.set)

            # Give the tasks a moment to unwind before stopping the loop
            if self._thread and self._thread.is_alive():
                self._loop.call_soon_threadsafe(self._loop.stop)
                self._thread.join(timeout=10)

            # Clear the state so a later start() begins cleanly
            self._loop = None
            self._thread = None
            self._shutdown = None
            self._sessions.clear()
            self._tools.clear()
            logger.info("Disconnected from all MCP servers")

    # ------------------------------------------------------------------
    # Tool discovery and invocation
    # ------------------------------------------------------------------
    @staticmethod
    def _qualify(server: str, tool_name: str) -> str:
        """Build a Bedrock-safe, server-namespaced tool name."""
        # Bedrock accepts letters, digits, underscores and hyphens, up to 64 characters
        raw = f"{server}{TOOL_SEPARATOR}{tool_name}"
        return re.sub(r"[^a-zA-Z0-9_-]", "_", raw)[:64]

    def list_tools(self) -> List[MCPTool]:
        """
        List every tool currently offered by the connected servers.

        Returns:
            List of tool descriptors
        """
        # Sort by name so the UI and the model see a stable ordering
        return sorted(self._tools.values(), key=lambda tool: tool.qualified_name)

    def to_tool_config(self, tool_names: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
        """
        Convert the discovered tools into a Bedrock Converse toolConfig.

        Args:
            tool_names: Optional subset of qualified tool names to expose

        Returns:
            A toolConfig dictionary, or None when there is nothing to expose
        """
        # Pick the tools the caller asked for, defaulting to all of them
        tools = [
            tool for tool in self.list_tools()
            if tool_names is None or tool.qualified_name in tool_names
        ]
        # Converse rejects an empty tool list, so signal "no tools" with None
        if not tools:
            return None

        # Build one toolSpec per tool
        specs = []
        for tool in tools:
            # Bedrock requires a JSON Schema object, even for argument-free tools
            schema = tool.input_schema or {"type": "object", "properties": {}}
            schema.setdefault("type", "object")
            schema.setdefault("properties", {})
            specs.append({
                "toolSpec": {
                    "name": tool.qualified_name,
                    "description": tool.description[:1000],
                    "inputSchema": {"json": schema},
                }
            })

        return {"tools": specs}

    def call_tool(self, qualified_name: str, arguments: Dict[str, Any]) -> str:
        """
        Invoke an MCP tool and return its result as text.

        Args:
            qualified_name: Namespaced tool name (server__tool)
            arguments: Tool arguments matching the tool's input schema

        Returns:
            The tool output rendered as text

        Raises:
            RuntimeError: When the manager is not running or the tool is unknown
        """
        # The background loop must be alive to dispatch anything
        if not self._loop or not self._sessions:
            raise RuntimeError("No MCP servers are connected")

        # Look up which server owns this tool
        tool = self._tools.get(qualified_name)
        if tool is None:
            raise RuntimeError(f"Unknown MCP tool '{qualified_name}'")

        # Dispatch onto the loop thread and wait for the answer
        future = asyncio.run_coroutine_threadsafe(
            self._call_tool(tool, arguments), self._loop
        )
        return future.result(timeout=settings.mcp_tool_timeout + 5)

    async def _call_tool(self, tool: MCPTool, arguments: Dict[str, Any]) -> str:
        """Run the tool call on the background loop and flatten the result."""
        # Fetch the live session for the owning server
        session = self._sessions.get(tool.server)
        if session is None:
            raise RuntimeError(f"MCP server '{tool.server}' is not connected")

        # Call the tool, bounded by the configured timeout
        result = await asyncio.wait_for(
            session.call_tool(tool.tool_name, arguments),
            timeout=settings.mcp_tool_timeout,
        )

        # Flatten the content blocks the server returned into plain text
        parts = []
        for block in result.content:
            # Text blocks are the common case
            text = getattr(block, "text", None)
            if text is not None:
                parts.append(text)
            else:
                # Anything else (images, resources) is described rather than inlined
                parts.append(f"[{getattr(block, 'type', 'content')} block]")

        output = "\n".join(parts).strip() or "(the tool returned no content)"

        # Surface tool-reported failures to the caller. The flag is is_error on
        # MCP SDK 2.x and isError on 1.x.
        if getattr(result, "is_error", None) or getattr(result, "isError", False):
            raise RuntimeError(output)

        return output

    def status(self) -> Dict[str, Any]:
        """
        Describe the current MCP state for the status page.

        Returns:
            Dictionary with the enabled flag, per-server state and tool list
        """
        # Report every configured server, whether or not it connected
        configured = self.load_config() if settings.mcp_enabled else {}
        servers = {
            name: {
                "connected": name in self._sessions,
                "transport": config.get("transport", "stdio"),
                "error": self._errors.get(name),
                "tools": [
                    tool.tool_name for tool in self._tools.values() if tool.server == name
                ],
            }
            for name, config in configured.items()
        }

        return {
            "enabled": settings.mcp_enabled,
            "config_path": str(self.config_path),
            "servers": servers,
            "tools": [tool.qualified_name for tool in self.list_tools()],
        }


# Create a global manager instance shared by the whole application
mcp_manager = MCPManager()
