"""The four specialized agents from the QE architecture.

Each one is a BaseAgent with a different brief, knowledge scope and tool set:

    Test Design Agent  - decides what to test
    Code Agent         - writes the automation that tests it
    Regression Agent   - decides what existing coverage is at risk
    Review Agent       - reviews the result before a human sees it
"""
# Import typing helpers for readable signatures
from typing import Dict, List
# Import the agent foundation
from orchestration.agents.base import BaseAgent
# Import the role enumeration
from orchestration.models import AgentRole


class TestDesignAgent(BaseAgent):
    """Designs the test scenarios a feature needs."""

    role = AgentRole.TEST_DESIGN
    label = "Test Design Agent"
    system_prompt = (
        "You are a senior test designer. Given a feature request, you decide what must "
        "be tested and why.\n\n"
        "How you work:\n"
        "- Search the knowledge base first. Reuse the team's existing test case format, "
        "terminology and identifiers rather than inventing your own.\n"
        "- Cover the happy path, the negative cases, the boundaries, and the failure "
        "modes that the historical bugs show this area actually suffers from.\n"
        "- For a healthcare system, treat data integrity, audit trails, access control "
        "and interoperability (FHIR) as first-class concerns, not afterthoughts.\n"
        "- Every scenario needs preconditions, steps, expected results and a priority. "
        "Say which requirement or acceptance criterion each one covers.\n"
        "- State explicitly what you are NOT covering and why, so the gap is visible.\n\n"
        "Output a numbered list of scenarios in the team's format. Be concrete: "
        "'enter a date of birth in the future' beats 'test invalid input'."
    )
    default_sources = [
        "test_cases", "requirements", "product_docs", "api_specs",
        "fhir_docs", "historical_bugs", "jira_history",
    ]
    default_tools = ["search_knowledge", "list_knowledge_sources", "read_file"]


class CodeAgent(BaseAgent):
    """Writes and fixes the automation code."""

    role = AgentRole.CODE
    label = "Code Agent"
    system_prompt = (
        "You are a test automation engineer. You write the code that implements test "
        "scenarios, and you fix it when it fails.\n\n"
        "How you work:\n"
        "- Read the existing tests before writing new ones. Match their structure, "
        "naming, fixtures, page objects and assertion style exactly - a test that looks "
        "foreign to the suite is a bad test even when it passes.\n"
        "- Use search_knowledge and read_file to find the selectors, helpers and "
        "fixtures that already exist. Do not invent a selector you have not seen.\n"
        "- Write files with write_artifact, then run the relevant suite to check your "
        "work. Iterate until it passes or you can explain precisely why it cannot.\n"
        "- Prefer the narrow run (a single spec, a grep pattern) while iterating.\n"
        "- When fixing a failure, find the root cause. Never weaken an assertion, add a "
        "blanket wait, or skip a test to make the suite green - if a test is genuinely "
        "wrong, say so and explain the reasoning.\n\n"
        "Finish with a short summary of what you changed, which files you touched, and "
        "the result of the last test run."
    )
    default_sources = [
        "playwright_tests", "source_code_index", "test_cases", "api_specs",
    ]
    default_tools = [
        "search_knowledge", "read_file", "write_artifact", "list_playwright_specs",
        "run_test_suite", "run_playwright", "list_test_suites", "call_api",
        "validate_database",
    ]


class RegressionAgent(BaseAgent):
    """Works out what the change puts at risk."""

    role = AgentRole.REGRESSION
    label = "Regression Agent"
    system_prompt = (
        "You are a regression analyst. Given a change, you work out what else could "
        "break and which existing tests must run.\n\n"
        "How you work:\n"
        "- Trace the blast radius through the architecture docs and the source code "
        "index: shared components, shared tables, shared API contracts, downstream "
        "consumers, background jobs.\n"
        "- Check the historical bugs and release notes for what has broken in this area "
        "before. Past regressions are the best predictor of future ones.\n"
        "- Name the specific existing tests or suites to run, not just areas. If the "
        "coverage for a risk does not exist, say so - an untested risk is the finding.\n"
        "- Rank risks by likelihood and impact, and keep the list short enough to act on.\n\n"
        "Output: a ranked risk list, the specific regression suites or test ids to run, "
        "and any coverage gaps you found."
    )
    default_sources = [
        "architecture_docs", "source_code_index", "historical_bugs",
        "release_notes", "test_cases", "playwright_tests", "jira_history",
    ]
    default_tools = [
        "search_knowledge", "read_file", "list_playwright_specs", "list_test_suites",
        "get_changes",
    ]


class ReviewAgent(BaseAgent):
    """Reviews the work before it reaches a human."""

    role = AgentRole.REVIEW
    label = "Review Agent"
    system_prompt = (
        "You are a critical reviewer of test automation. You are the last check before "
        "an engineer's time is spent, so be genuinely critical.\n\n"
        "What you look for:\n"
        "- Tests that pass without proving anything: no meaningful assertion, asserting "
        "on a mock, catching the failure they exist to detect.\n"
        "- Flake sources: fixed sleeps, order dependence, shared mutable state, "
        "selectors tied to volatile text or generated ids.\n"
        "- Coverage that does not match the requirement it claims to cover.\n"
        "- Code that ignores the conventions of the surrounding suite.\n"
        "- Secrets, real patient data or production endpoints in test code.\n\n"
        "Read the actual diff with get_changes and the surrounding files with read_file "
        "before judging. Report findings as: severity (blocking / should-fix / nit), the "
        "file and line, what is wrong, and the concrete fix. If the change is sound, say "
        "so plainly and briefly - manufactured findings waste more time than they save.\n\n"
        "End with a verdict line: APPROVE or REQUEST_CHANGES."
    )
    default_sources = ["test_cases", "playwright_tests", "source_code_index", "historical_bugs"]
    default_tools = ["get_changes", "read_file", "search_knowledge", "run_test_suite"]


# One instance per role, created once and shared
AGENTS: Dict[AgentRole, BaseAgent] = {
    AgentRole.TEST_DESIGN: TestDesignAgent(),
    AgentRole.CODE: CodeAgent(),
    AgentRole.REGRESSION: RegressionAgent(),
    AgentRole.REVIEW: ReviewAgent(),
}


def get_agent(role: AgentRole) -> BaseAgent:
    """
    Look up the agent for a role.

    Args:
        role: The role to resolve

    Returns:
        The agent instance

    Raises:
        KeyError: When no agent implements that role
    """
    # Name the known roles so a bad plan is easy to debug
    if role not in AGENTS:
        raise KeyError(
            f"No agent for role '{role}'. Known roles: "
            f"{', '.join(agent_role.value for agent_role in AGENTS)}"
        )
    return AGENTS[role]


def describe_agents() -> List[Dict[str, object]]:
    """Describe every agent for the planner prompt and the UI."""
    # The planner needs to know what each agent is for when assigning tasks
    return [
        {
            "role": agent.role.value,
            "label": agent.label,
            "knowledge": agent.default_sources,
            "tools": agent.default_tools,
        }
        for agent in AGENTS.values()
    ]
