"""Database Validation tool - checks application state through an MCP server.

The database is reached over MCP rather than with a direct driver, so credentials
and the SQL surface stay in one place (the MCP server) and every other MCP client
gets the same access.
"""
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import the tool primitives
from orchestration.tools.base import Tool, ToolError, tool_registry
# Import the pipeline configuration for the configured MCP tool name
from orchestration.config import pipeline_config
# Import the MCP manager that owns the server connections
from core.mcp_client import mcp_manager
# Import settings for the MCP master switch
from config.settings import settings
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# Statements that change data - refused by default so validation stays read-only
WRITE_KEYWORDS = (
    "insert", "update", "delete", "drop", "truncate", "alter",
    "create", "grant", "revoke", "replace",
)


def _ensure_mcp() -> None:
    """Make sure an MCP connection exists, with an actionable error when it does not."""
    # MCP has to be switched on before anything can connect
    if not settings.mcp_enabled:
        raise ToolError(
            "Database validation needs MCP. Set MCP_ENABLED=true in .env and enable a "
            "database server in config/mcp_servers.json."
        )

    # Connect on first use so the pipeline works without a separate startup step
    if not mcp_manager.connected:
        logger.info("Connecting to MCP servers for database validation")
        mcp_manager.start()

    # Still nothing connected means the server failed to start
    if not mcp_manager.connected:
        raise ToolError(
            "No MCP servers are connected. Check the MCP Tools page for the connection "
            "error from your database server."
        )


def _is_read_only(sql: str) -> bool:
    """True when the statement only reads."""
    # Compare the first keyword, ignoring comments and leading whitespace
    statement = sql.strip().lstrip("(").lower()
    for line in statement.splitlines():
        line = line.strip()
        # Skip SQL comments before the first real keyword
        if not line or line.startswith("--") or line.startswith("/*"):
            continue
        return not line.startswith(WRITE_KEYWORDS)
    return False


def validate_database(
    query: str,  # The SELECT statement to run
    expectation: Optional[str] = None,  # What the result should show, for the record
    allow_write: bool = False  # Explicitly permit a data-changing statement
) -> Dict[str, Any]:
    """
    Run a read-only query against the application database via MCP.

    Args:
        query: SQL to run - SELECT statements only unless allow_write is set
        expectation: What the caller expected to see, recorded with the result
        allow_write: Permit a statement that changes data

    Returns:
        Dictionary with the query, its result and the expectation
    """
    # Make sure a server is available first
    _ensure_mcp()

    # Refuse writes unless the caller was explicit. The agent's prompt also says
    # not to modify data, but a check here is worth more than an instruction.
    if not _is_read_only(query) and not allow_write:
        raise ToolError(
            "Refusing to run a statement that modifies data. Database validation is "
            "read-only; pass allow_write=true only if a human asked for a write."
        )

    # The MCP tool that executes SQL, configured per project
    tool_name = pipeline_config.database_tool
    if not tool_name:
        raise ToolError("No database_tool configured in config/pipeline.json")

    # Run it through the MCP server
    logger.info(f"Database validation via {tool_name}")
    output = mcp_manager.call_tool(tool_name, {"sql": query})

    return {
        "query": query,
        "expectation": expectation,
        "result": output,
        "via": tool_name,
    }


def list_database_tools() -> Dict[str, Any]:
    """
    List the database-related tools the connected MCP servers expose.

    Returns:
        Dictionary with the available tool names and their descriptions
    """
    # Connect if needed, then report what is reachable
    _ensure_mcp()

    return {
        "configured_tool": pipeline_config.database_tool,
        "available": [
            {"name": tool.qualified_name, "description": tool.description}
            for tool in mcp_manager.list_tools()
        ],
    }


# Register the database validation tools
tool_registry.register_all([
    Tool(
        name="validate_database",
        description=(
            "Run a read-only SQL query against the application database through the "
            "configured MCP server, to check that the application actually stored what "
            "the test expected. Use this for state assertions that the UI or API cannot "
            "show. Statements that modify data are refused."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "SELECT statement to run"},
                "expectation": {
                    "type": "string",
                    "description": "What you expect the result to show",
                },
            },
            "required": ["query"],
        },
        handler=validate_database,
        layer="Database Validation",
    ),
    Tool(
        name="list_database_tools",
        description=(
            "List the database tools available through MCP, including schema inspection "
            "tools. Call this when you need to know what tables or columns exist."
        ),
        input_schema={"type": "object", "properties": {}},
        handler=list_database_tools,
        layer="Database Validation",
    ),
])
