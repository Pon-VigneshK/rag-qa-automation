"""End-to-end tests for the QE pipeline: planning, execution, validation, packaging."""
# Import json to build the planner's response
import json
# Import pytest for assertions and fixtures
import pytest
# Import the pipeline and its data model
from orchestration.pipeline import QEPipeline
from orchestration.models import FeatureRequest, PipelineStage, TaskStatus
# Import the stub helpers
from tests.conftest import text_turn, tool_turn

# A workspace whose one test fails until an agent fixes it
BROKEN_WORKSPACE = {
    "tests/test_mrn.py": "def test_mrn():\n    assert 1 == 2, 'MRN lookup returned nothing'\n",
}
# The content a fixing agent writes
FIXED_TEST = "def test_mrn():\n    assert 'MRN123' == 'MRN123'\n"

# A plan that also contains two entries the planner must reject
PLAN_WITH_INVALID_TASKS = {
    "rationale": "Design the MRN scenarios, implement them, then review.",
    "tasks": [
        {"id": "t1", "description": "Design MRN search scenarios", "agent": "test_design",
         "knowledge_sources": ["test_cases"], "tools": ["search_knowledge"],
         "acceptance": "Numbered scenarios"},
        {"id": "t2", "description": "Implement the MRN tests", "agent": "code",
         "depends_on": ["t1"], "tools": ["write_artifact", "run_test_suite"]},
        {"id": "t3", "description": "Review the diff", "agent": "review",
         "depends_on": ["t2"], "tools": ["get_changes"]},
        {"id": "t4", "description": "Do magic", "agent": "wizard"},
        {"id": "t5", "description": "", "agent": "code"},
    ],
}


def make_request(title="Patient search by MRN"):
    """A feature request to drive the pipeline with."""
    return FeatureRequest(
        title=title,
        description="As a clinician I can search for a patient by medical record number.",
        ticket_key="EHR-1423",
    )


def build_router(code_behaviour):
    """
    Build a router that answers as whichever agent is asking.

    Args:
        code_behaviour: Callable taking the turn number and returning a response,
            used for the Code Agent
    """
    state = {"code_turns": 0}

    def router(system, kwargs):
        """Answer based on which agent's system prompt is in the request."""
        if "planning agent" in system:
            return text_turn(json.dumps(PLAN_WITH_INVALID_TASKS))
        if "senior test designer" in system:
            return text_turn("1. Exact MRN match\n2. Unknown MRN\n3. Empty MRN")
        if "regression analyst" in system:
            return text_turn("Risk 1: the shared patient index. Run unit_tests.")
        if "critical reviewer" in system:
            return text_turn("No blocking findings.\n\nAPPROVE")
        if "test automation engineer" in system:
            state["code_turns"] += 1
            return code_behaviour(state["code_turns"], kwargs)
        return text_turn("ok")

    return router


def fixes_immediately(turn, kwargs):
    """A Code Agent that writes the fix, runs the suite, then reports."""
    if turn == 1:
        return tool_turn("tu1", "write_artifact",
                         {"path": "tests/test_mrn.py", "content": FIXED_TEST})
    if turn == 2:
        return tool_turn("tu2", "run_test_suite", {"suite": "unit_tests"})
    return text_turn("Fixed the MRN assertion; unit_tests is green.")


def test_the_planner_drops_invalid_tasks(configured_pipeline, scripted_runtime):
    """Unknown agents and empty descriptions are dropped, not fatal."""
    configured_pipeline(BROKEN_WORKSPACE)
    scripted_runtime(router=build_router(fixes_immediately))

    run = QEPipeline().run(make_request())

    # Five planned, two invalid, three usable
    assert len(run.plan.tasks) == 3
    assert {task.agent.value for task in run.plan.tasks} == {"test_design", "code", "review"}


def test_tasks_run_in_dependency_order(configured_pipeline, scripted_runtime):
    """Design must complete before code, and code before review."""
    configured_pipeline(BROKEN_WORKSPACE)
    scripted_runtime(router=build_router(fixes_immediately))

    started = []
    run = QEPipeline().run(
        make_request(),
        on_event=lambda name, payload: (
            started.append(payload["task_id"]) if name == "task_started" else None
        ),
    )

    by_role = {task.agent.value: task for task in run.plan.tasks}
    assert started.index(by_role["test_design"].id) < started.index(by_role["code"].id)
    assert started.index(by_role["code"].id) < started.index(by_role["review"].id)


def test_agent_tool_calls_change_the_workspace(configured_pipeline, scripted_runtime):
    """The Code Agent's write_artifact call reaches the real filesystem."""
    workspace = configured_pipeline(BROKEN_WORKSPACE)
    scripted_runtime(router=build_router(fixes_immediately))

    run = QEPipeline().run(make_request())

    assert (workspace / "tests/test_mrn.py").read_text() == FIXED_TEST
    code_result = next(r for r in run.results.values() if r.agent.value == "code")
    assert "tests/test_mrn.py" in code_result.artifacts
    assert [call.tool for call in code_result.tool_calls] == ["write_artifact", "run_test_suite"]


def test_a_green_run_packages_a_pull_request(configured_pipeline, scripted_runtime):
    """Passing gates produce a patch, a description, and a stop for human review."""
    configured_pipeline(BROKEN_WORKSPACE)
    scripted_runtime(router=build_router(fixes_immediately))

    run = QEPipeline().run(make_request())

    assert run.validations[-1].passed
    assert run.pull_request["created"] is True
    assert run.stage == PipelineStage.AWAITING_REVIEW
    assert run.succeeded

    # The description is built from what actually happened
    body = open(run.pull_request["description_file"], encoding="utf-8").read()
    assert "EHR-1423" in body
    assert "Quality gates" in body
    assert "APPROVE" in body

    # The branch name is derived from the title without doubling the prefix
    assert run.pull_request["branch"].startswith("ai/qe-patient-search-by-mrn")


def test_the_run_record_is_written(configured_pipeline, scripted_runtime):
    """Every run is inspectable after the fact."""
    workspace = configured_pipeline(BROKEN_WORKSPACE)
    scripted_runtime(router=build_router(fixes_immediately))

    run = QEPipeline().run(make_request())
    record = workspace / ".pipeline" / "runs" / f"{run.id}.json"

    assert record.exists()
    saved = json.loads(record.read_text())
    assert saved["id"] == run.id
    assert saved["plan"]["tasks"]
    assert saved["validations"]


def test_design_only_skips_validation_and_packaging(configured_pipeline, scripted_runtime):
    """A design-only run produces agent output without running or packaging anything."""
    configured_pipeline(BROKEN_WORKSPACE)
    scripted_runtime(router=build_router(fixes_immediately))

    run = QEPipeline().run(make_request(), skip_validation=True)

    assert run.validations == []
    assert run.pull_request is None
    assert run.stage == PipelineStage.AWAITING_REVIEW


def test_the_validation_loop_sends_real_failures_back_to_the_code_agent(
    configured_pipeline, scripted_runtime
):
    """A failing gate produces a fix task carrying the actual runner output."""
    configured_pipeline(BROKEN_WORKSPACE, max_fix_attempts=1)

    seen = {"failure_output": False}

    def never_fixes(turn, kwargs):
        """A Code Agent that reads the failure but cannot fix it."""
        prompt = kwargs["messages"][0]["content"][0]["text"]
        if "MRN lookup returned nothing" in prompt:
            seen["failure_output"] = True
        return text_turn("I could not fix it.")

    scripted_runtime(router=build_router(never_fixes))

    run = QEPipeline().run(make_request())

    assert seen["failure_output"], "the fix prompt must carry the real failure output"
    assert run.stage == PipelineStage.FAILED
    assert run.pull_request is None
    assert any("Quality gates did not pass" in error for error in run.errors)


def test_the_fix_budget_is_enforced(configured_pipeline, scripted_runtime):
    """The loop stops after max_fix_attempts rather than running forever."""
    configured_pipeline(BROKEN_WORKSPACE, max_fix_attempts=2)
    scripted_runtime(router=build_router(lambda turn, kwargs: text_turn("no fix")))

    run = QEPipeline().run(make_request())

    # Two fix attempts means three validation passes in total
    assert len(run.validations) == 3
    assert not run.validations[-1].passed
    assert run.stage == PipelineStage.FAILED


def test_a_gate_that_cannot_run_blocks_the_pipeline(configured_pipeline, scripted_runtime):
    """An unrunnable gate is not evidence that the code is good."""
    configured_pipeline(
        BROKEN_WORKSPACE,
        commands={"unit_tests": ["definitely-not-a-real-binary"], "api_tests": [],
                  "playwright_tests": [], "lint": []},
        max_fix_attempts=0,
    )
    scripted_runtime(router=build_router(fixes_immediately))

    run = QEPipeline().run(make_request())

    gate = run.validations[-1].gates[0]
    assert gate.status.value == "error"
    assert gate.blocking
    assert run.stage == PipelineStage.FAILED


def test_tasks_depending_on_a_failed_task_are_skipped(configured_pipeline, scripted_runtime):
    """A broken upstream task must not produce garbage downstream."""
    configured_pipeline(BROKEN_WORKSPACE)

    def router(system, kwargs):
        """Fail the design agent, which the code task depends on."""
        if "planning agent" in system:
            return text_turn(json.dumps(PLAN_WITH_INVALID_TASKS))
        if "senior test designer" in system:
            raise RuntimeError("the design agent is unavailable")
        return text_turn("ok")

    scripted_runtime(router=router)

    run = QEPipeline().run(make_request(), skip_validation=True)

    by_role = {task.agent.value: task for task in run.plan.tasks}
    assert by_role["test_design"].status == TaskStatus.FAILED
    assert by_role["code"].status == TaskStatus.SKIPPED
    assert by_role["review"].status == TaskStatus.SKIPPED
