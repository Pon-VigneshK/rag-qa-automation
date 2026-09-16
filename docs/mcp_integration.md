# MCP Integration

This project integrates the [Model Context Protocol](https://modelcontextprotocol.io)
in both directions.

| Direction | Module | Purpose |
|-----------|--------|---------|
| **Outbound** (MCP client) | `core/mcp_client.py`, `core/agent.py` | Let the QE assistant call tools on external servers while it answers |
| **Inbound** (MCP server) | `mcp_server/qe_server.py` | Let Claude Desktop, Cursor or any MCP client call into the QE knowledge base |

---

## 1. Outbound: giving the assistant tools

The knowledge base tells the assistant what the team *wrote down*. MCP tools tell it
what is *true in the running system right now*. A question like "how many patients
have no recorded gender?" cannot be answered from documents - it needs the database.

### Enable it

```env
# .env
MCP_ENABLED=true
MCP_CONFIG_PATH=./config/mcp_servers.json
MCP_TOOL_TIMEOUT=60
MCP_MAX_ITERATIONS=6
```

### Declare your servers

`config/mcp_servers.json` uses the same shape as the Claude Desktop and Cursor
config files, plus an `enabled` flag:

```json
{
  "mcpServers": {
    "mysql": {
      "enabled": true,
      "transport": "stdio",
      "command": "node",
      "args": ["../mcp-server-mysql/src/index.js"],
      "env": {
        "MYSQL_HOST": "${MYSQL_HOST}",
        "MYSQL_USER": "${MYSQL_USER}",
        "MYSQL_PASSWORD": "${MYSQL_PASSWORD}",
        "MYSQL_DATABASE": "${MYSQL_DATABASE}"
      }
    }
  }
}
```

`${VAR}` references are expanded from the process environment, so credentials stay
in `.env` and out of version control. Set `"enabled": false` to keep a definition
without connecting to it.

**Transports**

| `transport` | Required keys | Notes |
|-------------|---------------|-------|
| `stdio` (default) | `command`, `args` | The server runs as a child process. `cwd` and `env` are optional. Relative paths resolve from wherever you started the app. |
| `http` / `streamable-http` | `url` | Optional `headers` for auth. Works with both MCP SDK 1.x and 2.x. |

### Use it

- **MCP Tools page** - connect, browse each server's tools and schemas, and invoke a
  tool by hand to verify credentials.
- **Chat Assistant** - once servers are connected, a *Use live MCP tools* toggle
  appears. Answers then show a **Tool calls** expander with every call, its
  arguments and its raw output.
- **From code:**

  ```python
  from core.mcp_client import mcp_manager
  from core.rag_pipeline import rag_pipeline

  mcp_manager.start()
  result = rag_pipeline.query(
      "How many patients registered this week have no primary care provider?",
      use_tools=True,
  )
  print(result["answer"])
  for call in result["tool_calls"]:
      print(call["tool"], call["arguments"], call["status"])
  ```

### How the tool loop works

1. `MCPManager` connects to each server and lists its tools.
2. Tool names are namespaced `server__tool` (e.g. `mysql__list_tables`) so two
   servers can expose the same tool name, and sanitised to what Bedrock accepts.
3. Each MCP JSON Schema becomes a Bedrock Converse `toolSpec`.
4. `ToolAgent.run()` calls Converse. While the model returns `stopReason ==
   "tool_use"`, the agent executes each requested tool, appends the results as
   `toolResult` blocks and calls again - up to `MCP_MAX_ITERATIONS`.
5. A failing tool is reported back to the model as an error result rather than
   crashing the loop, so the model can try a different approach.

The MCP SDK is asynchronous and its transports must be opened and closed from the
same task, so `MCPManager` runs a dedicated background event loop with one
long-lived task per server. Synchronous callers (Streamlit, the services) use the
blocking helpers, which hand work to that loop.

### Safety

The agent's system prompt tells it not to modify data unless asked, but that is a
prompt, not a guarantee. **Point the MCP servers at a read-only account.** For the
MySQL server, grant `SELECT` only - it exposes `insert_record`, `update_records` and
`delete_records`, and the database is the only thing that can actually stop them.

---

## 2. Inbound: exposing this system over MCP

`mcp_server/qe_server.py` publishes the QE capabilities as MCP tools:

| Tool | What it does |
|------|--------------|
| `search_knowledge_base` | Semantic search across screenshots, test cases, Jira tickets and requirements |
| `ask_qe_assistant` | Full RAG question answering |
| `generate_test_cases` | Positive, negative and edge-case scenarios for a feature |
| `analyze_bug` | Match a defect against history and suggest a root cause |
| `extract_workflow` | Build an end-to-end user workflow from the knowledge base |
| `analyze_screenshot` | Vision analysis of a screenshot (elements, actions, bugs) |
| `knowledge_base_stats` | Document counts and the models in use |

Run it:

```bash
python -m mcp_server.qe_server
```

It speaks MCP over stdio, so it is normally launched by the client rather than by
hand. Register it in `claude_desktop_config.json` (or `.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "qe-ai-assistant": {
      "command": "/absolute/path/to/rag-qa-automation/venv/bin/python",
      "args": ["-m", "mcp_server.qe_server"],
      "cwd": "/absolute/path/to/rag-qa-automation",
      "env": {
        "AWS_REGION": "us-east-1",
        "AWS_PROFILE": "default"
      }
    }
  }
}
```

Use the interpreter from the project's virtual environment, set `cwd` to the
project root so `.env` and `data/chroma_db/` resolve, and make sure the process can
reach AWS credentials - the tools call Bedrock.

> stdout carries the MCP protocol itself. Anything a tool prints to stdout will
> corrupt the stream; this project's logger writes to stderr and to `logs/`.

---

## SDK compatibility

MCP Python SDK 2.0 renamed several APIs. Both generations are supported:

| Concept | SDK 1.x | SDK 2.x |
|---------|---------|---------|
| Server class | `mcp.server.fastmcp.FastMCP` | `mcp.server.mcpserver.MCPServer` |
| HTTP transport | `streamablehttp_client(url, headers=...)` → 3-tuple | `streamable_http_client(url, http_client=...)` → 2-tuple |
| Tool schema field | `tool.inputSchema` | `tool.input_schema` |
| Tool error flag | `result.isError` | `result.is_error` |

---

## Troubleshooting

**A server shows red on the MCP Tools page.** The message on the page is the
server's own failure, unwrapped from the anyio task group. Run the `command` and
`args` from the project root yourself - most failures are a wrong path, a missing
`node`/`npx`, or credentials that did not expand.

**The tool toggle never appears in Chat.** It needs all three: `MCP_ENABLED=true`,
a connected server, and at least one discovered tool.

**A tool times out.** Raise `MCP_TOOL_TIMEOUT`. Slow SQL is the usual cause.

**The model ignores the tools.** Tool descriptions come from the server. A server
with vague descriptions gives the model little to go on - make them specific about
when the tool should be used.
