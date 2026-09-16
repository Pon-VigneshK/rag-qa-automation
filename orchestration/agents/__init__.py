"""The specialized agents."""
# Re-export the agent foundation and the concrete specialists
from orchestration.agents.base import BaseAgent  # noqa: F401
from orchestration.agents.specialists import (  # noqa: F401
    AGENTS,
    CodeAgent,
    RegressionAgent,
    ReviewAgent,
    TestDesignAgent,
    describe_agents,
    get_agent,
)

# What `from orchestration.agents import *` exposes
__all__ = [
    "AGENTS", "BaseAgent", "CodeAgent", "RegressionAgent", "ReviewAgent",
    "TestDesignAgent", "describe_agents", "get_agent",
]
