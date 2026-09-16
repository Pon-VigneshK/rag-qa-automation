"""Tests for the MCP client and the Bedrock tool-use loop over MCP tools.

These spawn a real MCP server over stdio, so they are skipped when the MCP SDK is
not installed.
"""
# Import json for the server configuration
import json
# Import sys to launch the server with this interpreter
import sys
# Import pytest for assertions, fixtures and skipping
import pytest
# Import settings so MCP can be enabled for these tests
from config.settings import settings
# Import the stub helpers
from tests.conftest import text_turn, tool_turn

# Skip the whole module when the MCP SDK is absent
pytest.importorskip("mcp", reason="the MCP SDK is not installed")

# A minimal MCP server, written to disk by the fixture below
SERVER_SOURCE = '''
try:
    from mcp.server.mcpserver import MCPServer as Server
except ImportError:
    from mcp.server.fastmcp import FastMCP as Server

mcp = Server("test-server")


@mcp.tool()
def list_tables() -> str:
    """List the tables in the test database."""
    return "patients\\nvisits\\nlab_orders"


@mcp.tool()
def count_rows(table: str) -> str:
    """Count the rows in a table."""
    return f"{table} has 42 rows"


@mcp.tool()
def always_fails() -> str:
    """A tool that raises, to exercise error propagation."""
    raise ValueError("boom")


if __name__ == "__main__":
    mcp.run()
'''


@pytest.fixture
def mcp_servers(tmp_path, monkeypatch):
    """A connected MCPManager backed by a real stdio server."""
    # Write the server and a config pointing at it
    server = tmp_path / "server.py"
    server.write_text(SERVER_SOURCE, encoding="utf-8")

    config = tmp_path / "mcp_servers.json"
    config.write_text(json.dumps({"mcpServers": {
        "testdb": {"enabled": True, "transport": "stdio",
                   "command": sys.executable, "args": [str(server)]},
        "disabled": {"enabled": False, "transport": "stdio", "command": "false", "args": []},
    }}), encoding="utf-8")

    # Enable MCP for the duration of the test
    monkeypatch.setattr(settings, "mcp_enabled", True)

    from core.mcp_client import MCPManager
    manager = MCPManager(str(config))
    manager.start()

    yield manager

    # Always shut the server down, even when a test failed
    manager.stop()


def test_servers_connect_and_expose_namespaced_tools(mcp_servers):
    """Tools are namespaced server__tool so two servers can share a tool name."""
    assert mcp_servers.connected

    names = [tool.qualified_name for tool in mcp_servers.list_tools()]
    assert "testdb__list_tables" in names
    assert "testdb__count_rows" in names


def test_disabled_servers_are_not_connected(mcp_servers):
    """A server marked enabled=false is a definition, not a connection."""
    assert "disabled" not in mcp_servers.status()["servers"]


def test_mcp_tools_render_as_bedrock_tool_specs(mcp_servers):
    """MCP JSON Schemas are converted into what Converse accepts."""
    config = mcp_servers.to_tool_config()

    specs = {spec["toolSpec"]["name"]: spec for spec in config["tools"]}
    assert "testdb__count_rows" in specs

    schema = specs["testdb__count_rows"]["toolSpec"]["inputSchema"]["json"]
    assert schema["type"] == "object"
    assert "table" in schema["properties"]


def test_a_tool_subset_can_be_exposed(mcp_servers):
    """An agent can be given part of a server's surface."""
    assert len(mcp_servers.to_tool_config(["testdb__count_rows"])["tools"]) == 1
    assert mcp_servers.to_tool_config(["nope"]) is None


def test_tools_can_be_called_and_return_text(mcp_servers):
    """The manager flattens MCP content blocks into text for the model."""
    assert mcp_servers.call_tool("testdb__list_tables", {}) == "patients\nvisits\nlab_orders"
    assert mcp_servers.call_tool("testdb__count_rows", {"table": "patients"}) == "patients has 42 rows"


def test_a_failing_tool_raises_rather_than_returning_a_lie(mcp_servers):
    """A server-side error must not look like a successful result."""
    with pytest.raises(RuntimeError):
        mcp_servers.call_tool("testdb__always_fails", {})


def test_unknown_tools_are_rejected(mcp_servers):
    """A hallucinated tool name fails loudly."""
    with pytest.raises(RuntimeError, match="Unknown MCP tool"):
        mcp_servers.call_tool("testdb__imaginary", {})


def test_stopping_disconnects_every_server(mcp_servers):
    """Shutdown leaves no connections or advertised tools behind."""
    mcp_servers.stop()

    assert not mcp_servers.connected
    assert mcp_servers.list_tools() == []


def test_the_agent_runs_the_converse_tool_loop_over_mcp(mcp_servers, scripted_runtime, monkeypatch):
    """The tool agent executes MCP tools and feeds the results back to the model."""
    # Point the agent at this test's manager
    import core.agent as agent_module
    monkeypatch.setattr(agent_module.tool_agent, "mcp", mcp_servers)

    turns = {"count": 0}

    def router(system, kwargs):
        """Ask for a tool once, then answer."""
        turns["count"] += 1
        if turns["count"] == 1:
            return tool_turn("tu_1", "testdb__count_rows", {"table": "patients"})
        return text_turn("There are 42 patient rows.")

    runtime = scripted_runtime(router=router)

    result = agent_module.tool_agent.run("How many patients are there?")

    assert result["answer"] == "There are 42 patient rows."
    assert result["iterations"] == 2
    assert result["tool_calls"][0]["tool"] == "testdb__count_rows"
    assert result["tool_calls"][0]["status"] == "success"
    assert result["tool_calls"][0]["output"] == "patients has 42 rows"

    # The second request must carry the tool result back in Converse format
    messages = runtime.requests[1]["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant", "user"]
    tool_result = messages[2]["content"][0]["toolResult"]
    assert tool_result["toolUseId"] == "tu_1"
    assert tool_result["status"] == "success"


def test_a_failing_tool_is_reported_to_the_model_not_raised(
    mcp_servers, scripted_runtime, monkeypatch
):
    """The model gets an error result it can recover from."""
    import core.agent as agent_module
    monkeypatch.setattr(agent_module.tool_agent, "mcp", mcp_servers)

    turns = {"count": 0}

    def router(system, kwargs):
        turns["count"] += 1
        if turns["count"] == 1:
            return tool_turn("tu_2", "testdb__always_fails", {})
        return text_turn("That tool failed, so here is what I can say instead.")

    runtime = scripted_runtime(router=router)

    result = agent_module.tool_agent.run("trigger the failing tool")

    assert result["tool_calls"][0]["status"] == "error"
    assert runtime.requests[1]["messages"][2]["content"][0]["toolResult"]["status"] == "error"


def test_the_tool_loop_stops_at_the_iteration_cap(mcp_servers, scripted_runtime, monkeypatch):
    """A model that keeps calling tools is stopped and asked to answer."""
    import core.agent as agent_module
    monkeypatch.setattr(agent_module.tool_agent, "mcp", mcp_servers)

    scripted_runtime(router=lambda system, kwargs: tool_turn(
        "tu_n", "testdb__list_tables", {}
    ) if "final answer" not in str(kwargs["messages"][-1]) else text_turn("done"))

    result = agent_module.tool_agent.run("loop", max_iterations=3)

    assert result["iterations"] == 3
    assert result.get("truncated") is True
    assert len(result["tool_calls"]) == 3
