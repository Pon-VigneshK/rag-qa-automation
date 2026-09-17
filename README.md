# 🤖 QE AI Assistant

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Amazon Bedrock](https://img.shields.io/badge/amazon-bedrock-ff9900)](https://aws.amazon.com/bedrock/)
[![MCP](https://img.shields.io/badge/MCP-client%20%2B%20server-6b46c1)](https://modelcontextprotocol.io)
[![Streamlit](https://img.shields.io/badge/streamlit-1.29-red)](https://streamlit.io/)
[![Tests](https://img.shields.io/badge/tests-68%20passing-2f9e52)](#-testing)

An AI-powered Quality Engineering system that does two things:

1. **Assists** — analyses screenshots, generates test cases, triages bugs and answers
   questions from your team's own knowledge base.
2. **Automates** — takes a Jira story and drives it through planning, specialized
   agents, a tool layer and a validation loop until the quality gates pass and a
   pull request is ready for review.

Inference runs on **Amazon Bedrock** in your own AWS account. Live system access —
databases, files, issue trackers — runs over the **Model Context Protocol (MCP)**.

![System architecture](docs/architecture.png)

---

## Table of contents

- [What it does](#-what-it-does)
- [Architecture](#-architecture)
- [Prerequisites](#-prerequisites)
- [Installation](#-installation)
- [Feeding the knowledge base](#-feeding-the-knowledge-base)
- [Running the assistant](#-running-the-assistant)
- [Running the pipeline](#-running-the-pipeline)
- [MCP integration](#-mcp-integration)
- [Configuration](#-configuration)
- [Project structure](#-project-structure)
- [Testing](#-testing)
- [Troubleshooting](#-troubleshooting)
- [Limits](#-what-this-does-not-do)

---

## 🎯 What it does

### The assistant

| Capability | What it gives you |
|-----------|-------------------|
| **📸 Screenshot analysis** | UI elements, available actions, workflows and visual defects from a screenshot |
| **✍️ Test case generation** | Positive, negative and edge scenarios grounded in your existing test cases |
| **🐛 Bug analysis** | Pattern matching against defect history, severity assessment, root cause reasoning |
| **🔄 Workflow extraction** | End-to-end user workflows from screenshots or documentation |
| **💬 RAG chat** | Answers with sources — and, with MCP on, with live data from the running system |

### The pipeline

A story goes in; a validated pull request comes out.

![Pipeline flow](docs/pipeline_flow.png)

```bash
python run_pipeline.py \
  --title "Patient search by MRN" \
  --description "As a clinician I can search for a patient by medical record number..." \
  --ticket EHR-1423
```

Everything above **Engineer Review** is automated. Review, merge and release stay
with people — the pipeline writes a patch and stops.

---

## 🏗️ Architecture

The diagrams above are generated from [`docs/generate_diagrams.py`](docs/generate_diagrams.py);
edit that file and re-run it rather than editing the images.

### Layers

| Layer | Module | Responsibility |
|-------|--------|----------------|
| **Inference** | `core/bedrock_client.py` | Every model call. Converse API for text, vision and tool use; InvokeModel for embeddings |
| **Retrieval** | `core/vector_store.py`, `core/embeddings.py` | ChromaDB collections, Bedrock embeddings |
| **Knowledge** | `knowledge/enterprise_knowledge.py` | The ten enterprise sources, their ingestion rules and scoped search |
| **RAG** | `core/rag_pipeline.py` | Retrieve-then-generate, optionally with live MCP tools |
| **MCP (out)** | `core/mcp_client.py`, `core/agent.py` | Connects to tool servers; runs the Converse tool-use loop |
| **MCP (in)** | `mcp_server/qe_server.py` | Exposes this system to Claude Desktop, Cursor and other MCP clients |
| **Orchestration** | `orchestration/` | Planner, specialized agents, tool layer, validation loop, pipeline |
| **Interfaces** | `app.py`, `run_pipeline.py` | Streamlit UI (11 pages) and the CLI |

### The four specialized agents

| Agent | Decides | Reads by default |
|-------|---------|------------------|
| **Test Design** | What must be tested and why | test cases, requirements, product docs, API specs, FHIR docs, historical bugs |
| **Code** | How it is implemented, and how failures get fixed | Playwright tests, source code index, test cases, API specs |
| **Regression** | What the change puts at risk | architecture docs, source index, historical bugs, release notes |
| **Review** | Whether it is good enough for a human | test cases, Playwright tests, source index, historical bugs |

A task's own knowledge sources and tools override these defaults, so the planner can
narrow an agent's scope per task.

### Guardrails

These live in the tools, not only in the prompts — a confused or misdirected agent
runs into them regardless of what it was told:

- `write_artifact` / `read_file` resolve paths and refuse anything outside the workspace
- `validate_database` refuses statements that modify data
- `call_api` refuses any host other than the configured `api_base_url`, and is inert until one is set
- Commands run as argument lists, never through a shell, and every suite has a timeout
- A suite with no configured command is **skipped**, not silently passed
- A gate that cannot run counts as **blocking** — an unrunnable gate is not evidence of success
- Nothing is ever pushed or merged

---

## 📋 Prerequisites

**1. Python 3.10+**

```bash
python --version
```

**2. An AWS account with Bedrock model access.** Enable it once per region in the
Bedrock console (*Bedrock → Model access → Manage model access*) for:

- a Claude model — covers both text and vision
- an Amazon Titan Text Embeddings model

**3. AWS credentials** on the default credential chain:

```bash
aws configure          # or: aws sso login, or an EC2/ECS/EKS instance role
aws sts get-caller-identity
```

Minimum IAM policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream",
        "bedrock:Converse",
        "bedrock:ConverseStream"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": ["bedrock:ListFoundationModels", "bedrock:ListInferenceProfiles"],
      "Resource": "*"
    }
  ]
}
```

The two `List*` actions only power the System Status page; inference works without them.

**4. Node.js 18+** — optional, only to run the MySQL MCP server.

Inference happens in AWS, so a laptop is enough hardware. Budget ~2 GB of disk for
the Python environment and the local vector store.

---

## 🚀 Installation

```bash
# 1. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate          # Windows: .\venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure
cp .env.example .env
```

Then set your region and model IDs in `.env`:

```env
AWS_REGION=us-east-1
BEDROCK_TEXT_MODEL_ID=us.anthropic.claude-opus-5
BEDROCK_VISION_MODEL_ID=us.anthropic.claude-opus-5
BEDROCK_EMBED_MODEL_ID=amazon.titan-embed-text-v2:0
```

**Check which model IDs your account can actually invoke:**

```bash
aws bedrock list-inference-profiles --region $AWS_REGION \
  --query 'inferenceProfileSummaries[].inferenceProfileId' --output table

aws bedrock list-foundation-models --region $AWS_REGION \
  --query "modelSummaries[?contains(modelId,'titan-embed')].modelId" --output table
```

Most Claude models on Bedrock must be called through a **cross-region inference
profile** — the `us.` / `eu.` / `apac.` prefixed ID — not the bare model ID. The
**System Status** page lists every ID available to you and can run a live invocation
check, because a model can be listed and still be denied by IAM.

> ⚠️ Changing `BEDROCK_EMBED_MODEL_ID` or `BEDROCK_EMBED_DIMENSIONS` invalidates the
> vector store. Delete `data/chroma_db/` and re-ingest, so every vector comes from the
> same model.

---

## 📚 Feeding the knowledge base

The agents are only as good as what they can read.

```bash
# What exists and how much is in it
python training/ingest_knowledge.py --list

# Ingest one source
python training/ingest_knowledge.py --source api_specs

# Point the code sources at the real repository
python training/ingest_knowledge.py --source source_code_index --dir ../my-app/src
python training/ingest_knowledge.py --source playwright_tests --dir ../my-app/tests/e2e

# Everything, from the default directories
python training/ingest_knowledge.py
```

| Source key | Default directory | What belongs there |
|-----------|-------------------|--------------------|
| `test_cases` | `data/test_cases/` | Existing manual and automated test cases |
| `product_docs` | `data/knowledge/product_docs/` | Feature specs, user guides, business rules |
| `api_specs` | `data/knowledge/api_specs/` | OpenAPI/Swagger files, endpoint contracts |
| `fhir_docs` | `data/knowledge/fhir_docs/` | FHIR resources, profiles, interoperability rules |
| `jira_history` | `data/jira_tickets/` | Past stories and defects |
| `release_notes` | `data/knowledge/release_notes/` | Per-release change logs |
| `architecture_docs` | `data/knowledge/architecture_docs/` | Design docs, service boundaries, data flows |
| `historical_bugs` | `data/knowledge/historical_bugs/` | Defect write-ups and root causes |
| `playwright_tests` | `tests/e2e/` | Existing e2e tests, page objects, selectors |
| `source_code_index` | `src/` | Application source |

Dependency and build directories (`node_modules`, `.git`, `dist`, `venv`, …) are
skipped automatically, as are code files over 400 KB. JSON files are rendered one
record per block before chunking. Full detail:
[`data/knowledge/README.md`](data/knowledge/README.md).

The RAG assistant also has its own legacy ingestion for the demo dataset:

```bash
python training/train_model.py     # sample test cases, Jira tickets and screenshots
```

---

## 🎮 Running the assistant

```bash
streamlit run app.py
```

Opens at `http://localhost:8501` with 11 pages:

| Page | What it does |
|------|--------------|
| 🏠 **Home** | Overview and navigation guide |
| 🚀 **QE Pipeline** | Run a story end to end with live progress, per-agent output and gate results |
| 📸 **Screenshot Analyzer** | Elements, actions, workflows or visual bugs from an image |
| ✍️ **Test Case Generator** | From a description or from a screenshot |
| 🐛 **Bug Analyzer** | Screenshot defects, pattern matching, severity, regression suggestions |
| 🔄 **Workflow Extractor** | Workflows from screenshots or from the knowledge base |
| 💬 **Chat Assistant** | RAG Q&A with sources, plus a live-MCP-tools toggle |
| 🔌 **MCP Tools** | Connect servers, browse their tools, invoke one by hand |
| 📚 **Knowledge Layer** | Inspect, ingest and search the ten sources |
| 📤 **Upload Data** | Add screenshots, test cases or Jira tickets |
| ⚙️ **System Status** | Bedrock model access, live invocation check, MCP state, vector store counts |

---

## 🔄 Running the pipeline

```bash
# From a title and description
python run_pipeline.py --title "..." --description "..." --ticket EHR-1423

# From a story file
python run_pipeline.py --from-file stories/EHR-1423.md

# Plan and design only — no test runs, no pull request
python run_pipeline.py --title "..." --design-only

# Machine readable, for CI
python run_pipeline.py --from-file story.md --json
```

Exit code is `0` when the run reaches engineer review and `1` otherwise, so it can
gate a CI job. Every run is written to `data/pipeline_runs/runs/<run-id>.json` — the
plan, each task's output, every tool call and every validation pass.

Start with `--design-only` on a new story: a full run is typically 15–30 Bedrock
calls, and seeing the plan first is cheap.

Full documentation: [`docs/qe_pipeline.md`](docs/qe_pipeline.md).

---

## 🔌 MCP integration

The integration runs in both directions.

**Outbound — the assistant calls tools.** The knowledge base says what the team
*wrote down*; MCP tools say what is *true in the running system right now*.

```env
MCP_ENABLED=true
```

Declare servers in `config/mcp_servers.json` (same shape as Claude Desktop and
Cursor, plus an `enabled` flag):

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

`${VAR}` references are expanded from the environment, so credentials stay in `.env`.

> 🔒 Point MCP servers at a **read-only** database account. The agent's prompt says
> not to modify data and `validate_database` refuses writes, but the database grant
> is the only thing that actually enforces it.

**Inbound — other clients call this system.**

```bash
python -m mcp_server.qe_server
```

Exposes `search_knowledge_base`, `ask_qe_assistant`, `generate_test_cases`,
`analyze_bug`, `extract_workflow`, `analyze_screenshot` and `knowledge_base_stats`.

Full setup, both directions, plus SDK 1.x/2.x differences:
[`docs/mcp_integration.md`](docs/mcp_integration.md).

---

## 🛠️ Configuration

### `.env` — models, credentials, MCP

```env
# AWS / Bedrock
AWS_REGION=us-east-1
BEDROCK_TEXT_MODEL_ID=us.anthropic.claude-opus-5
BEDROCK_VISION_MODEL_ID=us.anthropic.claude-opus-5
BEDROCK_EMBED_MODEL_ID=amazon.titan-embed-text-v2:0
BEDROCK_EMBED_DIMENSIONS=1024
BEDROCK_MAX_RETRIES=5
BEDROCK_READ_TIMEOUT=300
# Newer Claude models reject sampling parameters — leave false unless yours accepts one
BEDROCK_USE_TEMPERATURE=false

# MCP
MCP_ENABLED=false
MCP_CONFIG_PATH=./config/mcp_servers.json
MCP_TOOL_TIMEOUT=60
MCP_MAX_ITERATIONS=6

# RAG
TOP_K_RESULTS=5
SIMILARITY_THRESHOLD=0.7
CHUNK_SIZE=1000
CHUNK_OVERLAP=200

# Generation
MAX_TOKENS=8192
TEMPERATURE=0.7
```

### `config/pipeline.json` — what the pipeline runs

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
  "pull_request": { "mode": "patch", "base_branch": "main", "branch_prefix": "ai/qe-" }
}
```

| Key | Meaning |
|-----|---------|
| `workspace` | The repository the agents test and change — **point this at your app, not at this repo** |
| `commands` | The command behind each suite. An empty list means that suite is skipped |
| `quality_gates` | Which gates must pass, in order |
| `max_fix_attempts` | How many times failures go back to the Code Agent |
| `api_base_url` | The only host `call_api` may reach |
| `database_tool` | The MCP tool used for database validation (`server__tool`) |
| `pull_request.mode` | `patch` writes a patch; `branch` also commits to a local branch |

> Use a scratch checkout as the workspace. `write_artifact` modifies files in place
> and the pull request packaging diffs against `HEAD`.

---

## 📁 Project structure

```
rag-qa-automation/
├── app.py                          # Streamlit application (11 pages)
├── run_pipeline.py                 # Pipeline CLI
├── requirements.txt
├── .env.example                    # Copy to .env
│
├── config/
│   ├── settings.py                 # Typed settings from the environment
│   ├── pipeline.json               # Test commands, gates, workspace
│   └── mcp_servers.json            # MCP servers the assistant may call
│
├── core/                           # Model access, retrieval, MCP
│   ├── bedrock_client.py           # Converse API + embeddings
│   ├── embeddings.py               # Bedrock embeddings for the vector store
│   ├── vector_store.py             # ChromaDB collections
│   ├── rag_pipeline.py             # Retrieve-then-generate
│   ├── mcp_client.py               # MCP client (stdio + streamable HTTP)
│   └── agent.py                    # Converse tool-use loop over MCP tools
│
├── knowledge/
│   └── enterprise_knowledge.py     # The ten sources: ingestion and scoped search
│
├── orchestration/                  # The agentic pipeline
│   ├── pipeline.py                 # Plan → execute → validate → package
│   ├── planner.py                  # AI Planner Agent
│   ├── validation.py               # Validation loop and quality gates
│   ├── models.py                   # Plans, tasks, results, gates, run records
│   ├── config.py                   # Pipeline configuration
│   ├── agents/                     # Test Design, Code, Regression, Review
│   └── tools/                      # Test exec, Playwright, API, database, PR, knowledge
│
├── services/                       # The assistant's capabilities
│   ├── screenshot_analyzer.py
│   ├── test_case_generator.py
│   ├── bug_analyzer.py
│   └── workflow_extractor.py
│
├── mcp_server/
│   └── qe_server.py                # Exposes this system over MCP
│
├── prompts/                        # Prompt templates per capability
├── training/                       # Ingestion pipelines
├── tests/                          # 68 tests, no AWS calls
├── utils/                          # Logging, image and text helpers
├── data/
│   ├── knowledge/                  # The enterprise knowledge sources
│   ├── screenshots/ test_cases/ jira_tickets/
│   ├── chroma_db/                  # Vector store (generated)
│   └── pipeline_runs/              # Run records and patches (generated)
└── docs/
    ├── architecture.svg/.png       # System architecture
    ├── pipeline_flow.svg/.png      # Pipeline flow
    ├── generate_diagrams.py        # Regenerates both
    ├── qe_pipeline.md              # Pipeline documentation
    └── mcp_integration.md          # MCP documentation
```

---

## 🧪 Testing

```bash
pytest
```

68 tests covering Bedrock request shaping, the MCP client against a **live spawned
stdio server**, the tool-use loop, every tool guardrail, knowledge chunking, and the
full pipeline including the fix loop, the fix budget, unrunnable gates and dependency
skipping.

**No test calls AWS.** The Bedrock runtime is replaced by a scripted stub, so the
suite runs offline and costs nothing. MCP tests skip themselves when the SDK is absent.

```bash
pytest tests/test_pipeline.py -v      # one module
pytest -k "guardrail or refuse"       # the safety behaviour
```

---

## 🔧 Troubleshooting

### `NoCredentialsError` / "Unable to locate credentials"

```bash
aws sts get-caller-identity     # must succeed before the app will work
aws configure                   # or: aws sso login --profile <name>
```

Set `AWS_PROFILE` in `.env` when you use a named profile.

### `AccessDeniedException`

1. Enable model access in the Bedrock console for the region in `AWS_REGION`
2. Check the IAM policy allows `bedrock:Converse` and `bedrock:InvokeModel`
3. Confirm the model ID exists in your region — the System Status page lists every ID
   available to your account

### `ValidationException: The provided model identifier is invalid`

Use the cross-region inference profile ID (`us.` / `eu.` / `apac.` prefixed) from
`aws bedrock list-inference-profiles`, not the bare model ID.

### `ThrottlingException`

The client already retries with adaptive backoff — raise `BEDROCK_MAX_RETRIES`,
ingest in smaller batches, or request a Bedrock quota increase.

### Search results got worse after changing the embedding model

Vectors from two models are mixed in one collection. Delete `data/chroma_db/` and
re-run the ingestion.

### An MCP server will not connect

1. `MCP_ENABLED=true` in `.env`
2. Run the server's `command` and `args` by hand from the project root — most
   failures are a wrong path, a missing `node`/`npx`, or a `${VAR}` that did not expand
3. The error on the MCP Tools page is the server's own stderr — read it first

### The pipeline reports gates as "skipped"

That suite has no command in `config/pipeline.json`. A skipped gate is reported as
skipped, never as passed — check the gate list before trusting a green run.

---

## 🚫 What this does not do

- **It does not merge, push or deploy.** It stops at a patch or a local branch.
- **It does not replace review.** The Review Agent saves a human's attention; it does
  not substitute for it.
- **It cannot verify what it cannot run.** Unconfigured suites are skipped.
- **It is only as grounded as its knowledge layer.** With empty sources the agents
  fall back on general knowledge, which for a healthcare system is rarely enough. They
  are instructed to say when they found nothing rather than invent specifics.
- **Model output is not deterministic.** Two runs of the same story will differ; the
  run record exists so you can see what happened in a given run.

---

## 🙏 Acknowledgments

- **Amazon Bedrock** — managed foundation model inference
- **Anthropic** — Claude models for text and vision
- **Model Context Protocol** — open standard for tool access
- **ChromaDB** — vector database
- **Streamlit** — web application framework
- **OpenMRS** — demo EHR system

## 📚 Additional resources

- [Amazon Bedrock documentation](https://docs.aws.amazon.com/bedrock/)
- [Bedrock Converse API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html)
- [Model Context Protocol](https://modelcontextprotocol.io)
- [ChromaDB documentation](https://docs.trychroma.com/)
- [Streamlit documentation](https://docs.streamlit.io/)

---

**Built for Quality Engineers.** *Managed inference, grounded answers, and a human at
the end of every pipeline.*
