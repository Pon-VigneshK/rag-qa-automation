"""Tool-calling agent that lets Bedrock models drive MCP tools."""
# Import json to serialise tool arguments for the transcript
import json
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import the Bedrock client singleton
from core.bedrock_client import bedrock_client
# Import the MCP manager singleton
from core.mcp_client import mcp_manager
# Import application settings
from config.settings import settings
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# Default instructions given to the model when the caller does not supply any
DEFAULT_SYSTEM_PROMPT = (
    "You are a QA engineering assistant with expertise in software testing, test case "
    "creation and bug analysis. You have access to tools that can read live systems "
    "such as application databases. Use a tool whenever it would give you a factual "
    "answer instead of guessing, and state which data you used. Never modify data "
    "unless the user explicitly asked you to."
)


class ToolAgent:
    """Runs the Bedrock Converse tool-use loop against the connected MCP servers."""

    def __init__(self):
        """Initialize the agent with the shared Bedrock and MCP clients."""
        # Model access
        self.client = bedrock_client
        # Tool access
        self.mcp = mcp_manager
        # Log that the agent is ready
        logger.info("Initialized MCP tool agent")

    @property
    def available(self) -> bool:
        """True when MCP is enabled and at least one tool can be called."""
        # Without tools the agent has nothing to add over a plain generation call
        return settings.mcp_enabled and self.mcp.connected and bool(self.mcp.list_tools())

    def run(
        self,
        prompt: str,  # The task for the model
        system_prompt: Optional[str] = None,  # Optional system instructions
        tool_names: Optional[List[str]] = None,  # Optional subset of tools to expose
        max_iterations: Optional[int] = None,  # Optional round-trip limit
        max_tokens: Optional[int] = None  # Optional token limit
    ) -> Dict[str, Any]:
        """
        Answer a prompt, letting the model call MCP tools as needed.

        Args:
            prompt: The user task
            system_prompt: Optional system instructions
            tool_names: Restrict the model to these qualified tool names
            max_iterations: Maximum model/tool round trips
            max_tokens: Maximum tokens per model response

        Returns:
            Dictionary with the answer, the tool calls that were made and the
            number of iterations used
        """
        # Build the tool definitions the model may choose from
        tool_config = self.mcp.to_tool_config(tool_names) if self.available else None

        # Without tools this degrades to an ordinary generation call
        if tool_config is None:
            answer = self.client.generate_text(
                prompt=prompt,
                system_prompt=system_prompt or DEFAULT_SYSTEM_PROMPT,
                max_tokens=max_tokens,
            )
            return {"answer": answer, "tool_calls": [], "iterations": 1}

        # Seed the conversation with the user's task
        messages: List[Dict[str, Any]] = [
            {"role": "user", "content": [{"text": prompt}]}
        ]
        # Record every tool call so the UI can show what the model did
        tool_calls: List[Dict[str, Any]] = []
        # Cap the loop so a confused model cannot spin forever
        limit = max_iterations or settings.mcp_max_iterations

        # Each iteration is one model turn plus any tools it asked for
        for iteration in range(1, limit + 1):
            # Ask the model what to do next
            response = self.client.converse(
                messages=messages,
                system_prompt=system_prompt or DEFAULT_SYSTEM_PROMPT,
                tool_config=tool_config,
                max_tokens=max_tokens,
            )

            # Keep the assistant turn in the transcript, tool requests included
            assistant_message = response["output"]["message"]
            messages.append(assistant_message)

            # Anything other than a tool request means the model is finished
            if response.get("stopReason") != "tool_use":
                return {
                    "answer": self.client.extract_text(response),
                    "tool_calls": tool_calls,
                    "iterations": iteration,
                }

            # Run every tool the model asked for in this turn
            tool_results = []
            for block in assistant_message.get("content", []):
                # Skip the model's thinking-out-loud text blocks
                if "toolUse" not in block:
                    continue

                use = block["toolUse"]
                name = use["name"]
                arguments = use.get("input", {}) or {}
                logger.info(f"Model called MCP tool {name} with {json.dumps(arguments)}")

                try:
                    # Dispatch the call to the owning MCP server
                    output = self.mcp.call_tool(name, arguments)
                    status = "success"
                except Exception as e:
                    # Report the failure back to the model so it can recover
                    output = f"Tool call failed: {e}"
                    status = "error"
                    logger.error(f"MCP tool {name} failed: {e}")

                # Record the call for the caller's transcript
                tool_calls.append({
                    "tool": name,
                    "arguments": arguments,
                    "status": status,
                    "output": output,
                })

                # Build the toolResult block the model expects next
                tool_results.append({
                    "toolResult": {
                        "toolUseId": use["toolUseId"],
                        "content": [{"text": output}],
                        "status": status,
                    }
                })

            # All results for one assistant turn go back in a single user message
            messages.append({"role": "user", "content": tool_results})

        # The loop ran out of iterations - ask for a final answer without tools
        logger.warning(f"Tool loop hit the {limit} iteration limit - forcing an answer")
        final = self.client.converse(
            messages=messages + [{
                "role": "user",
                "content": [{
                    "text": "Stop calling tools and answer with what you have so far."
                }],
            }],
            system_prompt=system_prompt or DEFAULT_SYSTEM_PROMPT,
            max_tokens=max_tokens,
        )
        return {
            "answer": self.client.extract_text(final),
            "tool_calls": tool_calls,
            "iterations": limit,
            "truncated": True,
        }


# Create a global agent instance shared by the whole application
tool_agent = ToolAgent()
