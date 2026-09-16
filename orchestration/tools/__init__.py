"""The Tool Layer.

Importing this package registers every tool into the shared registry, which is what
the agents expose to Bedrock. Import it once before running the pipeline.
"""
# Import each tool module for its registration side effects
from orchestration.tools import api_automation  # noqa: F401
from orchestration.tools import database_validation  # noqa: F401
from orchestration.tools import knowledge  # noqa: F401
from orchestration.tools import playwright_tool  # noqa: F401
from orchestration.tools import pull_request_review  # noqa: F401
from orchestration.tools import test_execution  # noqa: F401
# Re-export the registry and the tool primitives
from orchestration.tools.base import Tool, ToolError, ToolRegistry, tool_registry  # noqa: F401

# What `from orchestration.tools import *` exposes
__all__ = ["Tool", "ToolError", "ToolRegistry", "tool_registry"]
