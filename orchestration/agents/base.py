"""Shared foundation for the specialized QE agents.

Every agent is the same machinery with a different brief: a system prompt, the
knowledge sources it reads by default, and the tools it is allowed to call. The
base class runs the Bedrock Converse tool-use loop over the tool registry.
"""
# Import json to render tool arguments in the transcript
import json
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import the Bedrock client
from core.bedrock_client import bedrock_client
# Import the knowledge layer
from knowledge.enterprise_knowledge import enterprise_knowledge
# Import the tool registry, which every tool module registers into
from orchestration.tools import tool_registry, ToolError
# Import the pipeline data model
from orchestration.models import AgentResult, AgentRole, Task, ToolCall
# Import settings for generation limits
from config.settings import settings
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# How many model/tool round trips a single agent task may take
DEFAULT_MAX_ITERATIONS = 8


class BaseAgent:
    """A specialized agent: one brief, one knowledge scope, one tool set."""

    # Which role this agent fills - set by each subclass
    role: AgentRole = None
    # Short label for logs and the UI
    label: str = "Agent"
    # The agent's standing instructions
    system_prompt: str = ""
    # Knowledge sources the agent reads when a task does not name any
    default_sources: List[str] = []
    # Tools the agent may call when a task does not name any
    default_tools: List[str] = []

    def __init__(self):
        """Wire the agent to the shared model, knowledge and tool layers."""
        # Model access
        self.client = bedrock_client
        # Knowledge access
        self.knowledge = enterprise_knowledge
        # Tool access
        self.tools = tool_registry
        logger.debug(f"Initialized {self.label}")

    # ------------------------------------------------------------------
    # Prompt construction
    # ------------------------------------------------------------------
    def build_context(self, task: Task, request_text: str) -> Dict[str, Any]:
        """
        Retrieve knowledge context for a task.

        Args:
            task: The task being worked on
            request_text: The originating feature request, for extra query terms

        Returns:
            The context bundle from the knowledge layer
        """
        # The task's own sources win; otherwise the agent's defaults apply
        sources = task.knowledge_sources or self.default_sources or None
        # Search on the task plus the request so both inform retrieval
        query = f"{task.description}\n{request_text}"
        return self.knowledge.build_context(query, sources)

    def build_prompt(
        self,
        task: Task,  # The task to perform
        request_text: str,  # The originating feature request
        context_text: str,  # Retrieved knowledge context
        prior_results: Optional[Dict[str, str]] = None  # Output of completed dependencies
    ) -> str:
        """
        Assemble the prompt for one task.

        Args:
            task: The task to perform
            request_text: The originating feature request
            context_text: Retrieved knowledge context
            prior_results: Output from tasks this one depends on

        Returns:
            The full user prompt
        """
        # Start from the feature request so the agent knows the goal
        sections = [
            "## Feature request",
            request_text,
            "",
            "## Your task",
            task.description,
        ]

        # State the acceptance criteria when the planner supplied any
        if task.acceptance:
            sections += ["", "## What a good result looks like", task.acceptance]

        # Feed in what the upstream agents already produced
        if prior_results:
            sections += ["", "## Output from earlier tasks"]
            for task_id, output in prior_results.items():
                sections += [f"### Task {task_id}", output]

        # Finally the retrieved knowledge
        if context_text:
            sections += [
                "",
                "## Knowledge base context",
                "These excerpts come from the team's own documentation and code. "
                "Prefer them over general assumptions, and follow the conventions they show.",
                "",
                context_text,
            ]
        else:
            sections += [
                "",
                "## Knowledge base context",
                "No relevant documents were found. Say so in your answer rather than "
                "inventing project-specific details.",
            ]

        return "\n".join(sections)

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    def run(
        self,
        task: Task,  # The task to perform
        request_text: str,  # The originating feature request
        prior_results: Optional[Dict[str, str]] = None,  # Output of dependencies
        max_iterations: int = DEFAULT_MAX_ITERATIONS  # Round-trip cap
    ) -> AgentResult:
        """
        Perform one task, calling tools as needed.

        Args:
            task: The task to perform
            request_text: The originating feature request
            prior_results: Output from tasks this one depends on
            max_iterations: Maximum model/tool round trips

        Returns:
            The agent's result, including its tool transcript
        """
        logger.info(f"{self.label} starting task {task.id}: {task.description[:80]}")

        # Retrieve the knowledge this task needs
        context = self.build_context(task, request_text)
        prompt = self.build_prompt(task, request_text, context["context_text"], prior_results)

        # Expose the tools this task is allowed to use
        tool_names = task.tools or self.default_tools or None
        tool_config = self.tools.to_tool_config(tool_names)

        # Track everything the agent does
        messages: List[Dict[str, Any]] = [{"role": "user", "content": [{"text": prompt}]}]
        tool_calls: List[ToolCall] = []
        artifacts: Dict[str, str] = {}

        try:
            # Each iteration is one model turn plus any tools it requested
            for iteration in range(1, max_iterations + 1):
                response = self.client.converse(
                    messages=messages,
                    system_prompt=self.system_prompt,
                    tool_config=tool_config,
                    max_tokens=settings.max_tokens,
                )

                # Keep the assistant turn, tool requests included
                assistant_message = response["output"]["message"]
                messages.append(assistant_message)

                # Anything other than a tool request means the agent is done
                if response.get("stopReason") != "tool_use":
                    return AgentResult(
                        task_id=task.id,
                        agent=self.role,
                        output=self.client.extract_text(response),
                        success=True,
                        artifacts=artifacts,
                        tool_calls=tool_calls,
                        knowledge_used=context["sources_used"],
                    )

                # Execute every tool the agent asked for this turn
                tool_results = []
                for block in assistant_message.get("content", []):
                    if "toolUse" not in block:
                        continue

                    use = block["toolUse"]
                    name = use["name"]
                    arguments = use.get("input", {}) or {}

                    output, status = self._invoke_tool(name, arguments)

                    # Remember files the agent wrote, so the run record lists them
                    if name == "write_artifact" and status == "success":
                        artifacts[arguments.get("path", "unknown")] = arguments.get("content", "")

                    tool_calls.append(ToolCall(
                        tool=name, arguments=arguments, status=status, output=output
                    ))
                    tool_results.append({
                        "toolResult": {
                            "toolUseId": use["toolUseId"],
                            "content": [{"text": output}],
                            "status": status,
                        }
                    })

                # All results for one turn go back in a single user message
                messages.append({"role": "user", "content": tool_results})

            # The loop ran out of turns - ask for the best answer available
            logger.warning(f"{self.label} hit the {max_iterations} iteration cap on {task.id}")
            final = self.client.converse(
                messages=messages + [{
                    "role": "user",
                    "content": [{"text": "Stop using tools and give your final answer now."}],
                }],
                system_prompt=self.system_prompt,
                max_tokens=settings.max_tokens,
            )
            return AgentResult(
                task_id=task.id,
                agent=self.role,
                output=self.client.extract_text(final),
                success=True,
                artifacts=artifacts,
                tool_calls=tool_calls,
                knowledge_used=context["sources_used"],
            )

        except Exception as e:
            # A failed agent must not take the pipeline down - record and move on
            logger.error(f"{self.label} failed on task {task.id}: {e}")
            return AgentResult(
                task_id=task.id,
                agent=self.role,
                output="",
                success=False,
                artifacts=artifacts,
                tool_calls=tool_calls,
                knowledge_used=context["sources_used"],
                error=str(e),
            )

    def _invoke_tool(self, name: str, arguments: Dict[str, Any]) -> tuple:
        """
        Run one tool call, converting failures into a result the model can read.

        Args:
            name: Tool name the model used
            arguments: Arguments the model supplied

        Returns:
            Tuple of (output text, "success" or "error")
        """
        logger.info(f"{self.label} calling {name}({json.dumps(arguments, default=str)[:200]})")

        try:
            # Look the tool up and run it
            return self.tools.get(name).invoke(arguments), "success"
        except ToolError as e:
            # A configuration problem - tell the agent so it can work around it
            logger.warning(f"{name} unavailable: {e}")
            return f"Tool unavailable: {e}", "error"
        except Exception as e:
            # Any other failure is reported the same way rather than crashing the loop
            logger.error(f"{name} raised: {e}")
            return f"Tool call failed: {e}", "error"
