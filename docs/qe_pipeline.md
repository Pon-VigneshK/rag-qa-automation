# The QE AI Pipeline

An agentic pipeline that takes a Jira story and produces a reviewed, validated pull
request — stopping at engineer review, never merging on its own.

```mermaid
flowchart TB
    Engineer([Engineer]) --> Story[Jira Story / Feature Request]
    Story --> Planner[AI Planner Agent]

    Planner -.uses when needed.-> KL
    Planner --> Break[Break Feature into Tasks]
    Break --> Plan[Execution Plan]

    subgraph KL[Enterprise Knowledge Layer]
        direction LR
        K1[Test Cases] ~~~ K2[Product Docs] ~~~ K3[API Specs] ~~~ K4[FHIR Docs]
        K5[Jira History] ~~~ K6[Release Notes] ~~~ K7[Architecture Docs] ~~~ K8[Historical Bugs]
        K9[Playwright Tests] ~~~ K10[Source Code Index]
    end

    subgraph SA[Specialized Agents]
        direction LR
        Reg[Regression Agent] ~~~ Rev[Review Agent] ~~~ Code[Code Agent] ~~~ TD[Test Design Agent]
    end

    Plan --> SA
    KL --> SA

    subgraph TL[Tool Layer]
        direction LR
        T1[Test Execution] ~~~ T2[Pull Request Review] ~~~ T3[Playwright] ~~~ T4[API Automation] ~~~ T5[Database Validation]
    end

    SA --> TL
    TL --> VL[AI Validation Loop]

    VL --> U[Run Unit Tests]
    VL --> A[Run API Tests]
    VL --> P[Run Playwright Tests]
    U --> Gate{All quality gates pass?}
    A --> Gate
    P --> Gate

    Gate -- No --> Fix[AI Fixes Failures]
    Fix --> VL
    Gate -- Yes --> PR[Generate Pull Request]
    PR --> ER[Engineer Review]
    ER --> Merge[Merge to Main]
    Merge --> Prod([Production])
```

Everything up to **Generate Pull Request** is automated. **Engineer Review**,
**Merge to Main** and **Production** stay with people — the pipeline produces a
branch or patch and stops.

---

## Running it

```bash
# From a title and description
python run_pipeline.py \
  --title "Patient search by MRN" \
  --description "As a clinician I can search for a patient by medical record number..." \
  --ticket EHR-1423

# From a story file
python run_pipeline.py --from-file stories/EHR-1423.md

# Plan and design only - no test runs, no pull request
python run_pipeline.py --title "..." --design-only

# Machine readable output for CI
python run_pipeline.py --from-file story.md --json
```

The **QE Pipeline** page in the Streamlit app runs the same thing with live progress.

Exit code is `0` when the run reaches engineer review and `1` otherwise, so it can
gate a CI job.

---

## The stages

### 1. AI Planner Agent

`orchestration/planner.py`

Reads the knowledge layer first, then breaks the request into tasks, assigning each
to an agent with its knowledge sources, its tools and its acceptance criteria.
Returns JSON, which is parsed tolerantly (fenced or prose-wrapped JSON is recovered).

Tasks naming an unknown agent, an unknown tool or a dangling dependency are dropped
rather than failing the run. If nothing usable survives, a default
**design → implement → regression → review** plan is used, so a run always produces
work.

### 2. Specialized Agents

`orchestration/agents/specialists.py` — all four share `BaseAgent`, which runs the
Bedrock Converse tool-use loop.

| Agent | Decides | Default knowledge | Notable tools |
|-------|---------|-------------------|---------------|
| **Test Design** | What must be tested and why | test cases, requirements, product docs, API specs, FHIR docs, historical bugs, Jira history | `search_knowledge`, `read_file` |
| **Code** | How it is implemented, and how failures are fixed | Playwright tests, source code index, test cases, API specs | `write_artifact`, `run_test_suite`, `run_playwright`, `call_api`, `validate_database` |
| **Regression** | What the change puts at risk | architecture docs, source index, historical bugs, release notes | `search_knowledge`, `get_changes`, `list_test_suites` |
| **Review** | Whether it is good enough for a human | test cases, Playwright tests, source index, historical bugs | `get_changes`, `read_file`, `run_test_suite` |

A task's own `knowledge_sources` and `tools` override the agent's defaults, so the
planner can narrow an agent's scope per task.

Agents that fail are recorded and the run continues; tasks depending on a failed task
are skipped rather than run against missing input.

### 3. Tool Layer

`orchestration/tools/` — every tool registers into a shared registry and is exposed
to the model as a Bedrock `toolSpec`.

| Tool | Layer | What it does |
|------|-------|--------------|
| `run_test_suite`, `list_test_suites` | Test Execution | Runs a configured suite, parses pass/fail counts |
| `run_playwright`, `list_playwright_specs` | Playwright | Runs the e2e suite, narrowed to a spec or grep pattern |
| `call_api` | API Automation | Calls the app's HTTP API, restricted to `api_base_url` |
| `validate_database`, `list_database_tools` | Database Validation | Read-only SQL through the MCP database server |
| `get_changes`, `read_file`, `write_artifact` | Pull Request Review | Reads the diff, reads and writes workspace files |
| `search_knowledge`, `list_knowledge_sources` | Enterprise Knowledge | Semantic search across the knowledge layer |

**Guardrails built into the tools, not just the prompts:**

- `write_artifact` and `read_file` resolve paths and refuse anything outside the workspace.
- `validate_database` refuses statements that modify data unless `allow_write` is passed.
- `call_api` refuses any host other than the configured `api_base_url`, and is inert until one is set.
- Commands run as argument lists, never through a shell.
- Every suite has a timeout; a suite with no configured command is *skipped*, not failed.

### 4. AI Validation Loop

`orchestration/validation.py`

Runs the configured gates in order. On failure it builds a task carrying the **actual
runner output** and hands it to the Code Agent, then re-runs. It stops when the gates
pass or `max_fix_attempts` is spent.

The fix prompt explicitly forbids weakening assertions, adding blanket waits or
skipping tests, and tells the agent to say so if the failure is a real product defect
rather than a test problem.

A gate that cannot run at all counts as **blocking** — an unrunnable gate is not
evidence that the code is good.

### 5. Quality gate and pull request

No pull request is packaged unless every gate passes. When they do,
`prepare_pull_request` writes:

- a `.patch` file of the full diff
- a `.md` description built from what each agent produced, the files written and the
  gate results, including how many fix cycles were needed

In `"mode": "branch"` it also creates a local branch and commits. It never pushes and
never merges.

Every run is written to `data/pipeline_runs/runs/<run-id>.json` — plan, per-task
output, every tool call, every validation pass.

---

## Configuration

`config/pipeline.json`:

```json
{
  "workspace": "../my-app",
  "commands": {
    "unit_tests": ["python", "-m", "pytest", "-q"],
    "api_tests": ["python", "-m", "pytest", "-q", "tests/api"],
    "playwright_tests": ["npx", "playwright", "test", "--reporter=line"],
    "lint": ["ruff", "check", "."]
  },
  "quality_gates": ["lint", "unit_tests", "api_tests", "playwright_tests"],
  "timeouts": { "default": 900, "playwright_tests": 1800 },
  "max_fix_attempts": 3,
  "api_base_url": "https://staging.example.com",
  "database_tool": "mysql__execute_query",
  "artifacts_dir": "data/pipeline_runs",
  "pull_request": { "mode": "patch", "base_branch": "main", "branch_prefix": "ai/qe-" }
}
```

| Key | Meaning |
|-----|---------|
| `workspace` | The repository the agents test and change. Point this at your app, not at this repo. |
| `commands` | The command behind each suite. **Empty means the suite is skipped.** |
| `quality_gates` | Which gates must pass, in order |
| `max_fix_attempts` | How many times failures go back to the Code Agent |
| `api_base_url` | The only host `call_api` may reach |
| `database_tool` | The MCP tool used for database validation (`server__tool`) |
| `pull_request.mode` | `patch` writes a patch; `branch` also commits to a local branch |

---

## Feeding the knowledge layer

The agents are only as good as what they can read. See
[`data/knowledge/README.md`](../data/knowledge/README.md) for the directory layout.

```bash
python training/ingest_knowledge.py --list
python training/ingest_knowledge.py --source source_code_index --dir ../my-app/src
python training/ingest_knowledge.py --source playwright_tests --dir ../my-app/tests/e2e
python training/ingest_knowledge.py
```

Re-run ingestion after significant changes; the index is a snapshot, not a live view.

---

## What this does not do

Being explicit about the boundaries:

- **It does not merge, push, or deploy.** It stops at a patch or a local branch.
- **It does not replace review.** The Review Agent is a first pass that saves a human's
  attention, not a substitute for it.
- **It cannot verify what it cannot run.** A suite with no configured command is
  skipped, and a skipped gate is reported as skipped — read the gate list before
  trusting a green run.
- **It is only as grounded as its knowledge layer.** With empty sources the agents
  fall back on general knowledge, which for a healthcare system is rarely enough. The
  agents are told to say when they found nothing rather than invent specifics.
- **Model output is not deterministic.** Two runs of the same story will differ. The
  run record exists so you can see exactly what happened in a given run.

---

## Cost and safety

Each run makes many model calls — one per agent turn, plus one per tool round trip.
A four-task plan with a fix cycle is typically 15-30 Bedrock calls. Start with
`--design-only` on a new story to see the plan before spending a full run.

Point the pipeline's `workspace` at a scratch checkout, not a working tree you have
uncommitted changes in: `write_artifact` modifies files in place, and
`prepare_pull_request` diffs against `HEAD`.
