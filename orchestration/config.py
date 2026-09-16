"""Pipeline configuration - the commands and paths the tool layer drives."""
# Import json to read the configuration file
import json
# Import copy to keep the defaults immutable
import copy
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import Path for file handling
from pathlib import Path
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# Where the pipeline configuration lives by default
DEFAULT_CONFIG_PATH = Path("config/pipeline.json")

# Everything the pipeline needs, with defaults that work for a Python project.
# A project overrides only the keys it needs in config/pipeline.json.
DEFAULT_CONFIG: Dict[str, Any] = {
    # Repository the pipeline tests and changes. "." means this repository.
    "workspace": ".",
    # Commands behind each test suite. An empty list disables that suite.
    "commands": {
        "unit_tests": ["python", "-m", "pytest", "-q"],
        "api_tests": [],
        "playwright_tests": [],
        "lint": [],
    },
    # Which gates must pass before a pull request is generated, in order
    "quality_gates": ["lint", "unit_tests", "api_tests", "playwright_tests"],
    # How long each command may run
    "timeouts": {"default": 900, "playwright_tests": 1800},
    # How many times the Code Agent may try to fix failing gates
    "max_fix_attempts": 3,
    # Base URL the API automation tool is allowed to call
    "api_base_url": "",
    # MCP tool used for database validation, as server__tool
    "database_tool": "mysql__execute_query",
    # Where run records and generated artifacts are written
    "artifacts_dir": "data/pipeline_runs",
    # Pull request generation
    "pull_request": {
        # "patch" writes a .patch file and a PR description for a human to open;
        # "branch" additionally creates a local git branch and commits to it
        "mode": "patch",
        "base_branch": "main",
        "branch_prefix": "ai/qe-",
    },
}


class PipelineConfig:
    """Loads and exposes the pipeline configuration."""

    def __init__(self, path: Optional[str] = None):
        """
        Load the configuration, falling back to the built-in defaults.

        Args:
            path: Path to the configuration file
        """
        # Remember where the configuration came from
        self.path = Path(path or DEFAULT_CONFIG_PATH)
        # Start from a deep copy so the defaults are never mutated
        self.data = copy.deepcopy(DEFAULT_CONFIG)

        # Overlay whatever the project configured
        if self.path.exists():
            try:
                overrides = json.loads(self.path.read_text(encoding="utf-8"))
                self._merge(self.data, overrides)
                logger.info(f"Loaded pipeline config from {self.path}")
            except (json.JSONDecodeError, OSError) as e:
                logger.error(f"Could not read {self.path}, using defaults: {e}")
        else:
            logger.info(f"No {self.path} found - using default pipeline configuration")

    @staticmethod
    def _merge(base: Dict[str, Any], overrides: Dict[str, Any]):
        """Merge overrides into base, recursing into nested dictionaries."""
        # A shallow update would drop sibling keys inside "commands" or "timeouts"
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(base.get(key), dict):
                PipelineConfig._merge(base[key], value)
            else:
                base[key] = value

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def workspace(self) -> str:
        """Repository the pipeline operates on."""
        return self.data["workspace"]

    @property
    def max_fix_attempts(self) -> int:
        """How many times failures may be sent back to the Code Agent."""
        return int(self.data["max_fix_attempts"])

    @property
    def artifacts_dir(self) -> Path:
        """Directory run records and generated files are written to."""
        return Path(self.data["artifacts_dir"])

    @property
    def api_base_url(self) -> str:
        """Base URL the API automation tool may call."""
        return self.data.get("api_base_url", "")

    @property
    def database_tool(self) -> str:
        """The MCP tool used for database validation."""
        return self.data.get("database_tool", "")

    @property
    def pull_request(self) -> Dict[str, Any]:
        """Pull request generation settings."""
        return self.data["pull_request"]

    def command(self, suite: str) -> List[str]:
        """
        The command behind a suite name.

        Args:
            suite: Suite name such as "unit_tests"

        Returns:
            The command as a list, empty when the suite is not configured
        """
        # An unconfigured suite returns an empty command, which callers treat as skip
        return list(self.data["commands"].get(suite, []))

    def timeout(self, suite: str) -> int:
        """Seconds the given suite may run for."""
        # Per-suite timeout, falling back to the default
        timeouts = self.data["timeouts"]
        return int(timeouts.get(suite, timeouts["default"]))

    def configured_suites(self) -> List[str]:
        """Suite names that actually have a command configured."""
        # Only suites with a command can run
        return [name for name, command in self.data["commands"].items() if command]

    def gates(self) -> List[str]:
        """The quality gates to evaluate, in order."""
        return list(self.data["quality_gates"])


# The configuration instance the tool layer and pipeline read
pipeline_config = PipelineConfig()
