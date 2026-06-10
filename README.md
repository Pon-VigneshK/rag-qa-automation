# 🤖 QE AI Assistant - AI-Powered Quality Engineering System

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/streamlit-1.29-red)](https://streamlit.io/)
[![Claude](https://img.shields.io/badge/claude-api-green)](https://platform.claude.com/)

An AI-powered Quality Engineering system for automated test case creation, bug analysis, and workflow extraction using the **Claude API** (Anthropic), RAG with ChromaDB, local sentence-transformers embeddings, and LangChain orchestration.

![System Architecture](docs/architecture_diagram.png)

## 🎯 Overview

This Project provides an intelligent QA assistant that acts like a real manual tester, capable of:

- **📸 Screenshot Analysis**: Analyze application UI screenshots to identify elements, workflows, and visual bugs
- **✍️ Test Case Generation**: Automatically generate comprehensive positive, negative, and edge case test scenarios
- **🐛 Bug Detection & Analysis**: Detect visual defects, match bug patterns, and perform root cause analysis
- **🔄 Workflow Extraction**: Map end-to-end user workflows from screenshots or documentation
- **💬 RAG-Powered Chat**: Ask questions and get context-aware answers from your knowledge base

### Key Features

✅ **Frontier-Model AI** - Claude handles both text generation and screenshot (vision) analysis  
✅ **No GPU Required** - Inference runs in the cloud; only lightweight embeddings run locally  
✅ **RAG Integration** - Retrieval Augmented Generation with ChromaDB vector store  
✅ **Production-Ready WebUI** - Beautiful Streamlit interface with 8 specialized pages  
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
    SA --> Vision[Claude Vision]
    TCG --> Text[Claude Text]
    BA --> Text
    WE --> Text
    
    RAG --> Embed[sentence-transformers<br/>local embeddings]
    
    VS --> Collections[(Screenshots<br/>Test Cases<br/>Jira Tickets<br/>Requirements)]
    
    Vision --> Claude[Claude API]
    Text --> Claude
```

---

## 📋 Prerequisites

### Required Software

1. **Python 3.10+**
   ```bash
   python --version  # Should be 3.10 or higher
   ```

2. **Claude API key** from [platform.claude.com](https://platform.claude.com/):
   - Create an account and generate an API key
   - Set it as `ANTHROPIC_API_KEY` in the `.env` file
   - Note: a claude.ai Pro/Max subscription is *not* API access — you need an API key with credits

### Hardware Requirements

LLM inference runs on Anthropic's cloud, so no GPU is needed:

- **RAM**: 8GB (16GB comfortable)
- **CPU**: Any modern 4-core processor
- **Disk Space**: ~5GB for dependencies, the embedding model, and data
- **Network**: Internet connection required (all generation/vision calls go to the Claude API)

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

### 4. Configure the API Key

Edit `.env` and set your Claude API key:

```env
ANTHROPIC_API_KEY=sk-ant-...
```

The local embedding model (`all-MiniLM-L6-v2`, ~90MB) downloads automatically from Hugging Face on first run.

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
1. ✅ Verify the Claude API and embedding model are available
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

#### 7. ⚙️ System Status
- Check Claude API availability
- View vector store statistics
- Verify system health

---

## 📁 Project Structure

```
c:/Users/Admin/Documents/poc/
├── app.py                          # Main Streamlit application
├── requirements.txt                # Python dependencies
├── .env                           # Environment configuration
├── README.md                      # This file
│
├── config/
│   └── settings.py                # Centralized configuration
│
├── core/
│   ├── claude_client.py          # Claude API integration
│   ├── vector_store.py           # ChromaDB management
│   ├── embeddings.py             # Embedding wrapper
│   └── rag_pipeline.py           # RAG orchestration
│
├── services/
│   ├── screenshot_analyzer.py    # Screenshot analysis
│   ├── test_case_generator.py   # Test case generation
│   ├── workflow_extractor.py    # Workflow extraction
│   └── bug_analyzer.py          # Bug analysis
│
├── training/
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
# Claude API Configuration
ANTHROPIC_API_KEY=sk-ant-...
CLAUDE_MODEL=claude-opus-4-8

# Embeddings (local, runs on CPU)
EMBED_MODEL=all-MiniLM-L6-v2

# RAG Settings
TOP_K_RESULTS=5
SIMILARITY_THRESHOLD=0.7

# LLM Settings
MAX_TOKENS=8192
```

**Model options** (set `CLAUDE_MODEL`): `claude-opus-4-8` (most capable, default), `claude-sonnet-4-6` (faster/cheaper), `claude-haiku-4-5` (fastest, simple tasks).

---

## 🔧 Troubleshooting

### Claude API Authentication Issues

**Problem**: "authentication_error" or 401 errors

**Solution**:
1. Verify `ANTHROPIC_API_KEY` is set correctly in `.env`
2. Check the key is active and has credits at [platform.claude.com](https://platform.claude.com/)

### Rate Limit Errors

**Problem**: "rate_limit_error" or 429 errors

**Solutions**:
1. The SDK retries automatically with backoff — transient 429s usually resolve on their own
2. Process screenshots in smaller batches
3. Check your rate-limit tier in the Claude Console

### Embedding Model Download Issues

**Problem**: sentence-transformers fails to load the model

**Solutions**:
1. Ensure internet access for the first run (the model downloads from Hugging Face, then is cached)
2. Reinstall: `pip install sentence-transformers`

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

- ⚠️ **Cloud Inference** - Prompts and screenshots are sent to the Claude API for processing; review [Anthropic's data policies](https://www.anthropic.com/legal/privacy) before using with sensitive data
- ✅ **Local Knowledge Base** - Embeddings and the ChromaDB vector store stay on your machine
- ✅ **No Telemetry** - ChromaDB telemetry disabled
- ✅ **API Key in .env** - Keep `.env` out of version control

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
- Check API status: [status.anthropic.com](https://status.anthropic.com/)

---

## 🙏 Acknowledgments

- **Anthropic** - Claude models and API
- **Hugging Face / sentence-transformers** - Local embedding models
- **ChromaDB** - Vector database
- **LangChain** - LLM orchestration framework
- **Streamlit** - Web application framework
- **OpenMRS** - Demo EHR system

---

## 📚 Additional Resources

- [Claude API Documentation](https://platform.claude.com/docs)
- [LangChain Documentation](https://python.langchain.com/)
- [ChromaDB Documentation](https://docs.trychroma.com/)
- [Streamlit Documentation](https://docs.streamlit.io/)

---

**Built with ❤️ for Quality Engineers**

*Making AI-powered testing accessible and effective.*
