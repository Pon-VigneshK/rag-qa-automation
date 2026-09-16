"""Tests for the tool layer, including the guardrails built into the tools."""
# Import pytest for assertions and fixtures
import pytest
# Importing the package registers every tool into the shared registry
from orchestration.tools import tool_registry
from orchestration.tools.base import Tool, ToolError, ToolRegistry

# A workspace with one passing and one failing test
WORKSPACE_FILES = {
    "tests/test_ok.py": "def test_ok():\n    assert 1 + 1 == 2\n",
    "tests/test_broken.py": "def test_broken():\n    assert 1 == 2, 'MRN lookup returned nothing'\n",
}


def test_every_tool_layer_is_registered():
    """All five tool layers from the architecture are present."""
    names = tool_registry.names()

    for expected in (
        "run_test_suite",        # Test Execution
        "run_playwright",        # Playwright
        "call_api",              # API Automation
        "validate_database",     # Database Validation
        "get_changes",           # Pull Request Review
        "search_knowledge",      # Enterprise Knowledge
    ):
        assert expected in names, f"{expected} is not registered"


def test_tools_render_as_valid_bedrock_tool_specs():
    """Bedrock requires an object schema with properties on every tool."""
    config = tool_registry.to_tool_config()

    assert config and config["tools"]
    for spec in config["tools"]:
        schema = spec["toolSpec"]["inputSchema"]["json"]
        assert schema["type"] == "object"
        assert "properties" in schema
        assert spec["toolSpec"]["description"]


def test_an_empty_tool_subset_yields_no_config():
    """Converse rejects an empty tool list, so the registry returns None instead."""
    assert tool_registry.to_tool_config(["does_not_exist"]) is None


def test_unknown_tools_are_skipped_not_fatal():
    """An agent asking for a tool that is not configured still gets the others."""
    tools = tool_registry.subset(["run_test_suite", "not_a_tool"])

    assert [tool.name for tool in tools] == ["run_test_suite"]


def test_structured_tool_output_is_rendered_as_json():
    """Handlers returning dictionaries are serialised for the model."""
    registry = ToolRegistry()
    registry.register(Tool(
        name="demo", description="d", input_schema={},
        handler=lambda: {"count": 2},
    ))

    assert '"count": 2' in registry.get("demo").invoke({})


# ---------------------------------------------------------------- test execution
def test_run_test_suite_parses_pass_and_fail_counts(configured_pipeline):
    """The runner output is parsed into counts, not just an exit code."""
    configured_pipeline(WORKSPACE_FILES)
    from orchestration.tools.test_execution import run_test_suite

    result = run_test_suite("unit_tests")

    assert result["status"] == "failed"
    assert result["totals"]["passed"] == 1
    assert result["totals"]["failed"] == 1
    assert "MRN lookup returned nothing" in result["output"]


def test_an_unconfigured_suite_is_skipped_not_failed(configured_pipeline):
    """Projects without API or Playwright tests must not be blocked by them."""
    configured_pipeline(WORKSPACE_FILES)
    from orchestration.tools.test_execution import run_test_suite

    assert run_test_suite("api_tests")["status"] == "skipped"


def test_parse_totals_handles_both_runner_dialects():
    """pytest and Playwright format their summaries differently."""
    from orchestration.tools.test_execution import parse_totals

    assert parse_totals("3 failed, 12 passed, 1 skipped in 4.21s") == {
        "failed": 3, "passed": 12, "skipped": 1,
    }
    assert parse_totals("5 passed (3.2s)", runner="playwright")["passed"] == 5


# ------------------------------------------------------------------- workspace
def test_files_can_be_written_and_read_back(configured_pipeline):
    """write_artifact and read_file are how agents change and inspect code."""
    workspace = configured_pipeline(WORKSPACE_FILES)
    from orchestration.tools.pull_request_review import read_file, write_artifact

    write_artifact("tests/test_new.py", "def test_new():\n    assert True\n")

    assert (workspace / "tests/test_new.py").exists()
    assert read_file("tests/test_new.py")["content"].startswith("def test_new")


def test_reading_a_missing_file_is_a_result_not_a_crash(configured_pipeline):
    """An agent may legitimately check whether a file exists."""
    configured_pipeline(WORKSPACE_FILES)
    from orchestration.tools.pull_request_review import read_file

    assert read_file("nope.py")["exists"] is False


@pytest.mark.parametrize("path", ["../escape.txt", "/etc/passwd", "tests/../../escape.txt"])
def test_writes_outside_the_workspace_are_refused(configured_pipeline, path):
    """Path containment is enforced in the tool, not left to the prompt."""
    configured_pipeline(WORKSPACE_FILES)
    from orchestration.tools.pull_request_review import write_artifact

    with pytest.raises(ToolError, match="outside the workspace"):
        write_artifact(path, "should never be written")


def test_get_changes_reports_the_working_diff(configured_pipeline):
    """The Review Agent reads the real diff rather than being told about it."""
    configured_pipeline(WORKSPACE_FILES)
    from orchestration.tools.pull_request_review import get_changes, write_artifact

    assert get_changes()["clean"] is True

    write_artifact("tests/test_ok.py", "def test_ok():\n    assert 2 + 2 == 4\n")
    changes = get_changes()

    assert changes["clean"] is False
    assert "tests/test_ok.py" in [entry["path"] for entry in changes["files"]]
    assert "2 + 2 == 4" in changes["diff"]


# ------------------------------------------------------------- database & API
@pytest.mark.parametrize("sql", [
    "SELECT * FROM patients",
    "  select 1",
    "-- a comment\nselect count(*) from visits",
])
def test_read_only_statements_are_allowed(sql):
    """Validation queries read; that is the whole point of the tool."""
    from orchestration.tools.database_validation import _is_read_only

    assert _is_read_only(sql) is True


@pytest.mark.parametrize("sql", [
    "DELETE FROM patients",
    "  update patients set mrn = 1",
    "DROP TABLE visits",
    "TRUNCATE audit_log",
])
def test_data_changing_statements_are_refused(sql):
    """A confused agent must not be able to modify the database through validation."""
    from orchestration.tools.database_validation import _is_read_only

    assert _is_read_only(sql) is False


def test_the_api_tool_is_inert_until_a_base_url_is_configured(configured_pipeline):
    """Without a configured target the tool refuses rather than guessing one."""
    configured_pipeline(WORKSPACE_FILES)
    from orchestration.tools.api_automation import _resolve_url

    with pytest.raises(ToolError, match="No api_base_url configured"):
        _resolve_url("/api/patients")


def test_the_api_tool_refuses_hosts_outside_the_configured_base(configured_pipeline):
    """Host containment stops the tool being used to reach arbitrary services."""
    configured_pipeline(WORKSPACE_FILES, api_base_url="https://app.example.com")
    from orchestration.tools.api_automation import _resolve_url

    assert _resolve_url("/api/patients") == "https://app.example.com/api/patients"

    with pytest.raises(ToolError, match="Refusing to call"):
        _resolve_url("https://evil.example.net/steal")
