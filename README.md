# 🤖 QE AI Assistant - AI-Powered Quality Engineering System

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/streamlit-1.29-red)](https://streamlit.io/)
[![Amazon Bedrock](https://img.shields.io/badge/amazon-bedrock-ff9900)](https://aws.amazon.com/bedrock/)
[![MCP](https://img.shields.io/badge/MCP-enabled-6b46c1)](https://modelcontextprotocol.io)

An AI-powered Quality Engineering system for automated test case creation, bug analysis, and workflow extraction, running on **Amazon Bedrock** with RAG over ChromaDB and **Model Context Protocol (MCP)** tool servers for live system access.

![System Architecture](docs/architecture_diagram.png)

## 🎯 Overview

This Project provides an intelligent QA assistant that acts like a real manual tester, capable of:

- **📸 Screenshot Analysis**: Analyze application UI screenshots to identify elements, workflows, and visual bugs
- **✍️ Test Case Generation**: Automatically generate comprehensive positive, negative, and edge case test scenarios
- **🐛 Bug Detection & Analysis**: Detect visual defects, match bug patterns, and perform root cause analysis
- **🔄 Workflow Extraction**: Map end-to-end user workflows from screenshots or documentation
- **💬 RAG-Powered Chat**: Ask questions and get context-aware answers from your knowledge base

### Key Features

✅ **Managed inference on AWS** - No model hosting to operate; requests stay inside your AWS account  
✅ **Multimodal** - Claude on Bedrock handles both screenshots and text; Titan handles embeddings  
✅ **RAG Integration** - Retrieval Augmented Generation with ChromaDB vector store  
✅ **MCP tool access** - The assistant can query live databases and other systems while it answers  
✅ **MCP server** - Exposes its own capabilities to Claude Desktop, Cursor and other MCP clients  
✅ **Agentic QE pipeline** - Turns a Jira story into a validated pull request via a planner, four specialized agents, a tool layer and an AI validation loop  
✅ **Production-Ready WebUI** - Streamlit interface with 11 specialized pages  
✅ **Healthcare Demo** - Pre-configured with OpenMRS EHR training data  

---

## 🏗️ System Architecture

```mermaid
graph TB
    User[User/QA Engineer] --> WebUI[Streamlit WebUI]
    WebUI --> RAG[RAG Orchestrator]
    WebUI --> Services[AI Services]

    Services --> SA[Screenshot Analyzer]
    Services --> TCG[Test Case Generator]
    Services --> BA[Bug Analyzer]
    Services --> WE[Workflow Extractor]

    RAG --> VS[ChromaDB Vector Store]
    RAG --> Agent[MCP Tool Agent]

    SA --> Bedrock[Amazon Bedrock Runtime]
    TCG --> Bedrock
    BA --> Bedrock
    WE --> Bedrock
    Agent --> Bedrock
    VS --> Bedrock

    Bedrock --> Claude[Claude - text and vision]
    Bedrock --> Titan[Titan Embeddings]

    Agent --> MCPClient[MCP Client]
    MCPClient --> MySQL[MySQL MCP Server]
    MCPClient --> Other[Any MCP Server]

    VS --> Collections[(Screenshots<br/>Test Cases<br/>Jira Tickets<br/>Requirements)]

    MCPServer[QE MCP Server] --> Services
    ClaudeDesktop[Claude Desktop / Cursor] --> MCPServer
```

### The agentic QE pipeline

On top of the assistant sits a pipeline that takes a feature request all the way to a
pull request:

```mermaid
flowchart LR
    Story[Jira Story] --> Planner[AI Planner Agent]
    Planner --> Plan[Execution Plan]
    Plan --> Agents[Test Design / Code / Regression / Review]
    Knowledge[(Enterprise Knowledge Layer)] --> Planner
    Knowledge --> Agents
    Agents --> Tools[Tool Layer]
    Tools --> Loop[AI Validation Loop]
    Loop --> Gate{Gates pass?}
    Gate -- No --> Fix[AI fixes failures] --> Loop
    Gate -- Yes --> PR[Pull Request] --> Human[Engineer Review]
```

```bash
python run_pipeline.py --title "Patient search by MRN" \
  --description "As a clinician I can search by medical record number..." \
  --ticket EHR-1423
```

Everything up to the pull request is automated; review and merge stay with people.
Full documentation: [`docs/qe_pipeline.md`](docs/qe_pipeline.md).

**Two directions of MCP integration:**

| Direction | Module | What it does |
|-----------|--------|--------------|
| **Outbound** (client) | `core/mcp_client.py` + `core/agent.py` | The assistant calls tools on MCP servers - query the app database, read files, check an issue tracker - while answering |
| **Inbound** (server) | `mcp_server/qe_server.py` | Any MCP client can call *into* this system to search the QE knowledge base, generate test cases or analyse screenshots |

---

## 📋 Prerequisites

### Required Software

1. **Python 3.10+**
   ```bash
   python --version  # Should be 3.10 or higher
   ```

2. **An AWS account with Amazon Bedrock model access**

   Enable model access once per region in the Bedrock console
   (*Bedrock → Model access → Manage model access*) for:

   - A Claude model for text **and** vision (one model covers both)
   - An Amazon Titan Text Embeddings model

3. **AWS credentials** available to the default credential chain:

   ```bash
   aws configure            # or aws sso login, or an EC2/ECS/EKS instance role
   aws sts get-caller-identity
   ```

   The minimum IAM policy the app needs:

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream", "bedrock:Converse", "bedrock:ConverseStream"],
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

   The two `List*` actions back the System Status page; inference works without them.

4. **Node.js 18+** - only if you want to run the MySQL MCP server (optional)

### Hardware Requirements

Inference runs in AWS, so a laptop is enough. Budget ~2GB disk for the Python
environment and the local ChromaDB vector store.

---

## 🚀 Installation

### 1. Clone or Download Project

```bash
cd c:\Users\Admin\Documents\poc
```

### 2. Create Virtual Environment

```powershell
# Create virtual environment
python -m venv venv

# Activate virtual environment
.\venv\Scripts\activate

# You should see (venv) in your terminal prompt
```

### 3. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 4. Configure AWS and verify model access

Copy the example environment file and set your region and model IDs:

```bash
cp .env.example .env
```

```env
AWS_REGION=us-east-1
BEDROCK_TEXT_MODEL_ID=us.anthropic.claude-opus-5
BEDROCK_VISION_MODEL_ID=us.anthropic.claude-opus-5
BEDROCK_EMBED_MODEL_ID=amazon.titan-embed-text-v2:0
```

List what your account can actually invoke and paste a matching ID:

```bash
aws bedrock list-inference-profiles --region $AWS_REGION \
  --query 'inferenceProfileSummaries[].inferenceProfileId' --output table

aws bedrock list-foundation-models --region $AWS_REGION \
  --query "modelSummaries[?contains(modelId,'titan-embed')].modelId" --output table
```

Cross-region inference profiles are prefixed by geography (`us.`, `eu.`, `apac.`)
and are usually the right choice for Claude models. The **System Status** page in
the app lists every ID available to you and can run a live invocation check.

> **Changing `BEDROCK_EMBED_MODEL_ID` or `BEDROCK_EMBED_DIMENSIONS` invalidates the
> vector store.** Delete `data/chroma_db/` and re-run the ingestion so every vector
> comes from the same model.

---

## 📊 Training Data & Model Setup

### Included Sample Data

The project comes with realistic healthcare EHR training data:

- **10 Test Cases** - Patient registration, search, visits, authentication
- **10 Jira Tickets** - UI bugs, validation errors, security issues
- **Screenshot placeholders** - Ready for your OpenMRS screenshots

### Training the Model

#### Option 1: Quick Start (Use included sample data)

```powershell
python training/train_model.py
```

This will:
1. ✅ Verify the configured Bedrock models are available
2. 📋 Ingest 10 sample test cases
3. 🐛 Ingest 10 sample Jira tickets
4. 📸 Ingest any screenshots in `data/screenshots/`

#### Option 2: Collect OpenMRS Screenshots (Advanced)

```powershell
# Note: Requires Chrome browser and valid OpenMRS access
python data_collection/screenshot_capturer.py
```

#### Option 3: Add Your Own Data

1. **Screenshots**: Place PNG/JPG files in `data/screenshots/`
2. **Test Cases**: Add JSON files to `data/test_cases/` (see sample format)
3. **Jira Tickets**: Add JSON files to `data/jira_tickets/` (see sample format)

Then run:
```powershell
python training/train_model.py
```

---

## 🎮 Usage

### Starting the Application

```powershell
# Make sure virtual environment is activated
.\venv\Scripts\activate

# Start Streamlit app
streamlit run app.py
```

The application will open automatically in your default browser at `http://localhost:8501`

### Available Features

#### 1. 📸 Screenshot Analyzer
- Upload application screenshot
- Get comprehensive analysis:
  - UI elements identification
  - User actions available
  - Potential bugs detection
  - Workflow mapping

**Example Use Case:**
```
1. Navigate to "Screenshot Analyzer"
2. Upload patient registration form screenshot
3. Select "Comprehensive" analysis
4. Get detailed breakdown of all form fields, buttons, and workflows
```

#### 2. ✍️ Test Case Generator
- **From Description**: Enter feature description to generate test cases
- **From Screenshot**: Upload screenshot to auto-generate relevant tests

Generates:
- ✅ Positive test cases
- ❌ Negative test cases  
- 🔄 Edge case scenarios

**Example Use Case:**
```
1. Navigate to "Test Case Generator"
2. Enter: "Patient registration with mandatory fields: name, DOB, gender"
3. Select test types: Positive, Negative
4. Click "Generate Test Cases"
5. Get 10+ ready-to-use test cases
```

#### 3. 🐛 Bug Analyzer
- **Screenshot Analysis**: Upload screenshot to detect visual bugs
- **Pattern Analysis**: Describe bug to find similar historical issues
- **Severity Assessment**: Get AI-recommended priority and severity

**Example Use Case:**
```
1. Navigate to "Bug Analyzer"
2. Select "Screenshot Analysis"
3. Upload screenshot with UI issue
4. Get detailed bug report with severity, similar past bugs, and fix suggestions
```

#### 4. 🔄 Workflow Extractor
- Extract user workflows from screenshots
- Query workflows from knowledge base

**Example Use Case:**
```
1. Navigate to "Workflow Extractor"
2. Upload login page screenshot
3. Get complete authentication workflow steps
```

#### 5. 💬 Chat Assistant
- Ask questions about application
- Get RAG-powered answers with sources
- Context-aware conversations

**Example Questions:**
- "How do I test patient registration?"
- "What are common bugs in visit management?"
- "Show me test cases for search functionality"

#### 6. 📤 Upload Data
- Add new screenshots, test cases, or Jira tickets
- Real-time ingestion into vector store

#### 7. 🚀 QE Pipeline
- Run a feature request end to end with live progress
- See each agent's output, every tool call and every quality gate
- Review the generated pull request description before anyone opens it

#### 8. 📚 Knowledge Layer
- Inspect the ten enterprise knowledge sources and their document counts
- Ingest a directory into any source
- Search across sources to see what the agents will find

#### 9. 🔌 MCP Tools
- Connect to the MCP servers declared in `config/mcp_servers.json`
- Browse each server's tools and their input schemas
- Invoke a tool by hand to check credentials and connectivity

#### 10. ⚙️ System Status
- Check Bedrock model access (and run a live invocation check)
- List every model ID available to your account
- View MCP server connection state and vector store statistics

---

## 📁 Project Structure

```
rag-qa-automation/
├── app.py                          # Main Streamlit application
├── requirements.txt                # Python dependencies
├── .env                           # Environment configuration
├── README.md                      # This file
│
├── config/
│   ├── settings.py                # Centralized configuration
│   └── mcp_servers.json          # MCP servers the assistant may call
│
├── core/
│   ├── bedrock_client.py         # Amazon Bedrock integration (Converse + embeddings)
│   ├── mcp_client.py             # MCP client - connects to tool servers
│   ├── agent.py                  # Bedrock tool-use loop over MCP tools
│   ├── vector_store.py           # ChromaDB management
│   ├── embeddings.py             # Bedrock embedding wrapper
│   └── rag_pipeline.py           # RAG orchestration
│
├── mcp_server/
│   └── qe_server.py              # MCP server exposing this system's capabilities
│
├── knowledge/
│   └── enterprise_knowledge.py   # The ten knowledge sources the agents read
│
├── orchestration/                 # The agentic QE pipeline
│   ├── pipeline.py               # End-to-end flow: plan -> agents -> validate -> PR
│   ├── planner.py                # AI Planner Agent
│   ├── validation.py             # AI validation loop and quality gates
│   ├── models.py                 # Plans, tasks, results, gate reports, run records
│   ├── config.py                 # Pipeline configuration
│   ├── agents/                   # Test Design, Code, Regression, Review agents
│   └── tools/                    # Test execution, Playwright, API, database, PR tools
│
├── run_pipeline.py                # CLI entry point for the pipeline
│
├── services/
│   ├── screenshot_analyzer.py    # Screenshot analysis
│   ├── test_case_generator.py   # Test case generation
│   ├── workflow_extractor.py    # Workflow extraction
│   └── bug_analyzer.py          # Bug analysis
│
├── training/
│   ├── ingest_knowledge.py      # Enterprise knowledge ingestion
│   ├── ingest_screenshots.py    # Screenshot ingestion
│   ├── ingest_testcases.py     # Test case ingestion
│   ├── ingest_jira.py          # Jira ticket ingestion
│   └── train_model.py          # Training orchestrator
│
├── data/
│   ├── screenshots/             # Application screenshots
│   ├── test_cases/             # Test case JSON files
│   ├── jira_tickets/           # Jira ticket JSON files
│   └── chroma_db/              # Vector store (auto-created)
│
├── prompts/
│   ├── test_case_prompts.py    # Test generation prompts
│   ├── workflow_prompts.py     # Workflow prompts
│   └── bug_prompts.py          # Bug analysis prompts
│
└── utils/
    ├── image_utils.py           # Image processing
    └── logger.py                # Logging setup
```

---

## 🛠️ Configuration

Edit `.env` file to customize:

```env
# AWS / Bedrock
AWS_REGION=us-east-1
BEDROCK_TEXT_MODEL_ID=us.anthropic.claude-opus-5
BEDROCK_VISION_MODEL_ID=us.anthropic.claude-opus-5
BEDROCK_EMBED_MODEL_ID=amazon.titan-embed-text-v2:0
BEDROCK_EMBED_DIMENSIONS=1024
# Newer Claude models reject sampling parameters - leave false unless yours accepts one
BEDROCK_USE_TEMPERATURE=false

# MCP
MCP_ENABLED=false
MCP_CONFIG_PATH=./config/mcp_servers.json
MCP_TOOL_TIMEOUT=60
MCP_MAX_ITERATIONS=6

# RAG Settings
TOP_K_RESULTS=5
SIMILARITY_THRESHOLD=0.7

# LLM Settings
MAX_TOKENS=8192
TEMPERATURE=0.7
```

The pipeline has its own configuration in `config/pipeline.json` - which test
commands to run, which gates must pass, and where to write artifacts.

See [`docs/mcp_integration.md`](docs/mcp_integration.md) for MCP setup and
[`docs/qe_pipeline.md`](docs/qe_pipeline.md) for the pipeline in full.

---

## 🧪 Running the tests

```bash
pytest
```

68 tests covering the Bedrock request shaping, the MCP client against a live stdio
server, the tool layer's guardrails, the knowledge layer's chunking and the full
pipeline flow. **No test calls AWS** - the Bedrock runtime is replaced by a scripted
stub, so the suite runs offline and costs nothing.

The MCP tests are skipped automatically when the MCP SDK is not installed.

---

## 🔧 Troubleshooting

### Credentials Not Found

**Problem**: `NoCredentialsError` or `Unable to locate credentials`

**Solution**:
```bash
aws sts get-caller-identity     # must succeed before the app will work
aws configure                   # or: aws sso login --profile <name>
```
Set `AWS_PROFILE` in `.env` when you use a named profile.

### AccessDeniedException

**Problem**: `You don't have access to the model with the specified model ID`

**Solutions**:
1. Enable model access in the Bedrock console for the region in `AWS_REGION`
2. Check the IAM policy allows `bedrock:Converse` and `bedrock:InvokeModel`
3. Confirm the model ID exists in your region - the **System Status** page lists
   every ID available to your account

### ValidationException on the model ID

**Problem**: `The provided model identifier is invalid`

**Solution**: Most Claude models on Bedrock must be called through a *cross-region
inference profile*, not the bare model ID. Use the `us.`/`eu.`/`apac.` prefixed ID
from `aws bedrock list-inference-profiles`.

### ThrottlingException

**Problem**: `Too many requests`

**Solutions**:
1. The client already retries with adaptive backoff - raise `BEDROCK_MAX_RETRIES`
2. Ingest data in smaller batches
3. Request a Bedrock quota increase for the model

### Search results got worse after changing the embedding model

**Problem**: Vectors from two different embedding models are mixed in one collection

**Solution**: Delete `data/chroma_db/` and re-run `python training/train_model.py`.

### MCP server will not connect

**Problem**: The MCP Tools page shows a red server

**Solutions**:
1. Check `MCP_ENABLED=true` in `.env`
2. Run the server's command by hand from the project root - the `command`/`args`
   in `config/mcp_servers.json` must work from there
3. Confirm the `${VAR}` references in the config resolve (they read your `.env`)
4. The error shown on the page is the server's own stderr - read it first

### Import Errors

**Problem**: "Module not found" errors

**Solution**:
```powershell
# Ensure virtual environment is activated
.\venv\Scripts\activate

# Reinstall dependencies
pip install -r requirements.txt
```

---

## 📊 Training Data Format

### Test Case JSON Format

```json
{
  "test_cases": [
    {
      "id": "TC_001",
      "title": "Test case title",
      "feature": "Feature name",
      "priority": "High",
      "type": "Positive",
      "preconditions": "Prerequisites",
      "steps": ["Step 1", "Step 2"],
      "expected_result": "Expected outcome",
      "test_data": {"key": "value"}
    }
  ]
}
```

### Jira Ticket JSON Format

```json
{
  "jira_tickets": [
    {
      "id": "JIRA-001",
      "type": "Bug",
      "summary": "Bug summary",
      "priority": "High",
      "status": "Open",
      "component": "Component name",
      "description": "Detailed description",
      "steps_to_reproduce": ["Step 1", "Step 2"],
      "expected_behavior": "Expected",
      "actual_behavior": "Actual",
      "severity": "High"
    }
  ]
}
```

---

## 🎯 Demo Scenarios

### Scenario 1: Generate Test Cases for New Feature

1. Start application: `streamlit run app.py`
2. Navigate to "Test Case Generator"
3. Enter description: "Patient allergy management - add, edit, delete allergies"
4. Select: Positive, Negative, Edge Case
5. Click "Generate Test Cases"
6. Review and export generated test cases

### Scenario 2: Analyze Screenshot for Bugs

1. Take screenshot of application page (or use sample)
2. Navigate to "Bug Analyzer"
3. Upload screenshot
4. Get comprehensive bug analysis
5. Review similar historical bugs
6. Get severity recommendation

### Scenario 3: Extract Workflow

1. Upload screenshot of application workflow
2. Navigate to "Workflow Extractor"
3. Upload screenshot
4. Get complete workflow steps
5. Identify decision points and alternative paths

---

## 🚀 Performance Tips

1. **First Run**: Initial model loading takes 30-60 seconds
2. **Concurrent Requests**: Process one request at a time for better performance
3. **Screenshot Size**: Resize large screenshots (> 2MB) before upload
4. **Batch Processing**: For many screenshots, process in batches of 5-10

---

## 🔐 Security & Privacy

- ✅ **100% Local Processing** - No data leaves your machine
- ✅ **No Internet Required** - All models and processing are local
- ✅ **HIPAA-Friendly** - Suitable for healthcare projects
- ✅ **No Telemetry** - ChromaDB telemetry disabled

---


## 🤝 Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Submit a pull request

---

## 📧 Contact & Support

For issues or questions:
- Check troubleshooting section above
- Review logs in `logs/` directory
- Check CloudTrail for denied Bedrock calls

---

## 🙏 Acknowledgments

- **Amazon Bedrock** - Managed foundation model inference
- **Anthropic** - Claude models for text and vision
- **Model Context Protocol** - Open standard for tool access
- **ChromaDB** - Vector database
- **LangChain** - LLM orchestration framework
- **Streamlit** - Web application framework
- **OpenMRS** - Demo EHR system

---

## 📚 Additional Resources

- [Amazon Bedrock Documentation](https://docs.aws.amazon.com/bedrock/)
- [Bedrock Converse API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html)
- [Model Context Protocol](https://modelcontextprotocol.io)
- [LangChain Documentation](https://python.langchain.com/)
- [ChromaDB Documentation](https://docs.trychroma.com/)
- [Streamlit Documentation](https://docs.streamlit.io/)

---

**Built with ❤️ for Quality Engineers**

*Making AI-powered testing accessible, managed, and secure.*
