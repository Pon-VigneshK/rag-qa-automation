"""QE AI Assistant - Main Streamlit Application.

One script, eleven pages, selected by the sidebar radio. Streamlit re-runs this whole
file top to bottom on every interaction, which drives two conventions used throughout:

  * Heavy imports (the vector store, the agents, the MCP client) are imported INSIDE
    the page that needs them, not at module level. Importing them here would pay the
    cost of loading ChromaDB and boto3 on every rerun of every page.
  * Anything that must survive a rerun - chat history, the last pipeline run - lives
    in st.session_state. Ordinary local variables do not survive.

The pages themselves hold no business logic: each one collects input, calls into
core/, services/ or orchestration/, and renders what comes back.
"""
import streamlit as st
import json
import sys
from pathlib import Path

# Make the project importable when Streamlit runs this file as a script
sys.path.insert(0, str(Path(__file__).parent))

# Only the settings and the logger are safe to import at module level - both are cheap
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)

# Page configuration. Must be the first Streamlit call in the script, or Streamlit
# raises - this is why it sits above the CSS block rather than beside the sidebar.
st.set_page_config(
    page_title=settings.app_name,
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS. One large injected stylesheet rather than per-element styling, so the
# look stays consistent across pages and there is a single place to change it. The
# classes defined here (.main-header, .sub-header, .info-box, ...) are used by the
# st.markdown calls throughout the pages below.
st.markdown("""
<style>
    /* Import Google Fonts */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=Poppins:wght@400;500;600;700;800&display=swap');
    
    /* Global Styles */
    * {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    }
    
    /* Ensure text is visible */
    body, p, span, div, label, li, td, th {
        color: #2d3748 !important;
    }
    
    /* Streamlit specific text */
    .stMarkdown, .stMarkdown p, .stMarkdown li, .stMarkdown div {
        color: #2d3748 !important;
    }
    
    /* Main Container */
    .main {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 2rem;
    }
    
    .block-container {
        padding: 2rem 3rem !important;
        background: rgba(255, 255, 255, 0.95);
        border-radius: 24px;
        box-shadow: 0 20px 60px rgba(0, 0, 0, 0.15);
        backdrop-filter: blur(10px);
    }
    
    /* Headers */
    .main-header {
        font-family: 'Poppins', sans-serif;
        font-size: 3rem;
        font-weight: 800;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
        margin-bottom: 1.5rem;
        line-height: 1.2;
        letter-spacing: -0.02em;
    }
    
    .sub-header {
        font-family: 'Poppins', sans-serif;
        font-size: 1.75rem;
        font-weight: 700;
        color: #2d3748;
        margin-top: 2.5rem;
        margin-bottom: 1.25rem;
        letter-spacing: -0.01em;
    }
    
    /* Sidebar Styling */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #1a202c 0%, #2d3748 100%);
        padding: 1.5rem 1rem;
    }
    
    [data-testid="stSidebar"] * {
        color: #e2e8f0 !important;
    }
    
    [data-testid="stSidebar"] .stMarkdown {
        color: #e2e8f0 !important;
    }
    
    [data-testid="stSidebar"] .stMarkdown p,
    [data-testid="stSidebar"] .stMarkdown div,
    [data-testid="stSidebar"] .stMarkdown li {
        color: #e2e8f0 !important;
    }
    
    [data-testid="stSidebar"] h1, 
    [data-testid="stSidebar"] h2, 
    [data-testid="stSidebar"] h3 {
        color: #ffffff !important;
        font-family: 'Poppins', sans-serif;
    }
    
    /* Radio Buttons in Sidebar */
    [data-testid="stSidebar"] .stRadio > label {
        font-weight: 500;
        color: #cbd5e0 !important;
        font-size: 0.95rem;
    }
    
    [data-testid="stSidebar"] .stRadio > div {
        gap: 0.5rem;
    }
    
    [data-testid="stSidebar"] .stRadio label {
        padding: 0.75rem 1rem;
        border-radius: 12px;
        transition: all 0.3s ease;
        cursor: pointer;
        background: rgba(255, 255, 255, 0.05);
        margin-bottom: 0.5rem;
        font-size: 0.95rem;
        color: #e2e8f0 !important;
    }
    
    [data-testid="stSidebar"] .stRadio label span {
        color: #e2e8f0 !important;
    }
    
    [data-testid="stSidebar"] .stRadio label:hover {
        background: rgba(255, 255, 255, 0.1);
        transform: translateX(5px);
    }
    
    /* Info Boxes with Glassmorphism */
    .info-box {
        background: linear-gradient(135deg, rgba(102, 126, 234, 0.1) 0%, rgba(118, 75, 162, 0.1) 100%);
        padding: 1.5rem;
        border-radius: 16px;
        border: 2px solid rgba(102, 126, 234, 0.3);
        margin: 1.5rem 0;
        backdrop-filter: blur(10px);
        box-shadow: 0 8px 32px rgba(102, 126, 234, 0.1);
        transition: all 0.3s ease;
        color: #2d3748 !important;
    }
    
    .info-box * {
        color: #2d3748 !important;
    }
    
    .info-box:hover {
        transform: translateY(-4px);
        box-shadow: 0 12px 40px rgba(102, 126, 234, 0.2);
    }
    
    .success-box {
        background: linear-gradient(135deg, rgba(72, 187, 120, 0.1) 0%, rgba(56, 161, 105, 0.1) 100%);
        padding: 1.5rem;
        border-radius: 16px;
        border: 2px solid rgba(72, 187, 120, 0.3);
        margin: 1.5rem 0;
        backdrop-filter: blur(10px);
        box-shadow: 0 8px 32px rgba(72, 187, 120, 0.1);
        transition: all 0.3s ease;
        color: #2d3748 !important;
    }
    
    .success-box * {
        color: #2d3748 !important;
    }
    
    .success-box:hover {
        transform: translateY(-4px);
        box-shadow: 0 12px 40px rgba(72, 187, 120, 0.2);
    }
    
    .warning-box {
        background: linear-gradient(135deg, rgba(237, 137, 54, 0.1) 0%, rgba(246, 173, 85, 0.1) 100%);
        padding: 1.5rem;
        border-radius: 16px;
        border: 2px solid rgba(237, 137, 54, 0.3);
        margin: 1.5rem 0;
        backdrop-filter: blur(10px);
        box-shadow: 0 8px 32px rgba(237, 137, 54, 0.1);
        transition: all 0.3s ease;
        color: #2d3748 !important;
    }
    
    .warning-box * {
        color: #2d3748 !important;
    }
    
    .warning-box:hover {
        transform: translateY(-4px);
        box-shadow: 0 12px 40px rgba(237, 137, 54, 0.2);
    }
    
    /* Feature Cards */
    .feature-card {
        background: white;
        padding: 2rem;
        border-radius: 20px;
        box-shadow: 0 10px 40px rgba(0, 0, 0, 0.08);
        transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
        border: 1px solid rgba(0, 0, 0, 0.05);
        height: 100%;
    }
    
    .feature-card:hover {
        transform: translateY(-8px);
        box-shadow: 0 20px 60px rgba(102, 126, 234, 0.15);
        border-color: rgba(102, 126, 234, 0.3);
    }
    
    .feature-card h3 {
        font-family: 'Poppins', sans-serif;
        font-weight: 700;
        color: #2d3748;
        margin-bottom: 1rem;
        font-size: 1.5rem;
    }
    
    /* Buttons */
    .stButton > button {
        width: 100%;
        border-radius: 12px;
        font-weight: 600;
        font-size: 1rem;
        padding: 0.75rem 1.5rem;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        border: none;
        transition: all 0.3s ease;
        box-shadow: 0 4px 15px rgba(102, 126, 234, 0.3);
        font-family: 'Inter', sans-serif;
    }
    
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 25px rgba(102, 126, 234, 0.4);
        background: linear-gradient(135deg, #764ba2 0%, #667eea 100%);
    }
    
    .stButton > button:active {
        transform: translateY(0);
    }
    
    /* Input Fields */
    .stTextInput > div > div > input,
    .stTextArea > div > div > textarea,
    .stSelectbox > div > div > select {
        border-radius: 12px;
        border: 2px solid #e2e8f0;
        padding: 0.75rem 1rem;
        font-size: 1rem;
        transition: all 0.3s ease;
        font-family: 'Inter', sans-serif;
        color: #2d3748 !important;
    }
    
    .stTextInput input::placeholder,
    .stTextArea textarea::placeholder {
        color: #a0aec0 !important;
    }
    
    .stTextInput > div > div > input:focus,
    .stTextArea > div > div > textarea:focus,
    .stSelectbox > div > div > select:focus {
        border-color: #667eea;
        box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
    }
    
    /* File Uploader */
    [data-testid="stFileUploader"] {
        border-radius: 16px;
        border: 2px dashed #cbd5e0;
        padding: 2rem;
        background: linear-gradient(135deg, rgba(102, 126, 234, 0.03) 0%, rgba(118, 75, 162, 0.03) 100%);
        transition: all 0.3s ease;
    }
    
    [data-testid="stFileUploader"]:hover {
        border-color: #667eea;
        background: linear-gradient(135deg, rgba(102, 126, 234, 0.08) 0%, rgba(118, 75, 162, 0.08) 100%);
    }
    
    /* Expander */
    .streamlit-expanderHeader {
        background: linear-gradient(135deg, rgba(102, 126, 234, 0.05) 0%, rgba(118, 75, 162, 0.05) 100%);
        border-radius: 12px;
        font-weight: 600;
        font-family: 'Inter', sans-serif;
        padding: 1rem 1.5rem;
        transition: all 0.3s ease;
    }
    
    .streamlit-expanderHeader:hover {
        background: linear-gradient(135deg, rgba(102, 126, 234, 0.1) 0%, rgba(118, 75, 162, 0.1) 100%);
    }
    
    /* Metrics */
    [data-testid="stMetricValue"] {
        font-family: 'Poppins', sans-serif;
        font-size: 2rem;
        font-weight: 700;
        color: #2d3748;
    }
    
    [data-testid="stMetricLabel"] {
        font-weight: 600;
        color: #4a5568;
        font-size: 0.95rem;
    }
    
    /* Tables */
    table {
        border-radius: 12px;
        overflow: hidden;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.06);
    }
    
    thead tr {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        font-weight: 600;
    }
    
    tbody tr:hover {
        background-color: rgba(102, 126, 234, 0.05);
        transition: background-color 0.2s ease;
    }
    
    /* Divider */
    hr {
        margin: 2rem 0;
        border: none;
        height: 2px;
        background: linear-gradient(90deg, transparent, rgba(102, 126, 234, 0.3), transparent);
    }
    
    /* Chat Messages */
    .stChatMessage {
        border-radius: 16px;
        padding: 1.25rem;
        margin-bottom: 1rem;
        box-shadow: 0 2px 10px rgba(0, 0, 0, 0.05);
    }
    
    /* Success/Error/Warning Messages */
    .stSuccess, .stError, .stWarning, .stInfo {
        border-radius: 12px;
        padding: 1rem 1.25rem;
        font-weight: 500;
    }
    
    /* Spinner */
    .stSpinner > div {
        border-top-color: #667eea !important;
    }
    
    /* Image Containers */
    .stImage {
        border-radius: 16px;
        overflow: hidden;
        box-shadow: 0 10px 40px rgba(0, 0, 0, 0.1);
    }
    
    /* Column spacing */
    [data-testid="column"] {
        padding: 0.5rem;
    }
    
    /* Smooth Scrollbar */
    ::-webkit-scrollbar {
        width: 10px;
        height: 10px;
    }
    
    ::-webkit-scrollbar-track {
        background: #f1f1f1;
        border-radius: 10px;
    }
    
    ::-webkit-scrollbar-thumb {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 10px;
    }
    
    ::-webkit-scrollbar-thumb:hover {
        background: linear-gradient(135deg, #764ba2 0%, #667eea 100%);
    }
</style>
""", unsafe_allow_html=True)

# Sidebar: branding plus the radio that selects which page renders below. The radio's
# value drives the if/elif chain that makes up the rest of this file.
with st.sidebar:
    st.markdown("<h1 style='text-align: center;'>🤖 QE AI Assistant</h1>", unsafe_allow_html=True)
    st.markdown(f"<p style='text-align: center; color: #666;'>Version {settings.app_version}</p>", unsafe_allow_html=True)
    st.divider()
    
    # The selected label is compared directly against the page names below, so the
    # strings here and in the if/elif chain must stay in step
    page = st.radio(
        "Navigate",
        [
            "🏠 Home",
            "🚀 QE Pipeline",
            "📸 Screenshot Analyzer",
            "✍️ Test Case Generator",
            "🐛 Bug Analyzer",
            "🔄 Workflow Extractor",
            "💬 Chat Assistant",
            "🔌 MCP Tools",
            "📚 Knowledge Layer",
            "📤 Upload Data",
            "⚙️ System Status"
        ],
        label_visibility="collapsed"
    )



# ============================================================================
# Home - overview, capability summary and the navigation guide.
# ============================================================================
if page == "🏠 Home":
    st.markdown(
        """
        <h1 class='main-header' style='text-align:center; font-size: 42px; margin-bottom: 10px;'>
            🤖 QE AI Assistant
        </h1>
        <p style='text-align:center; font-size:18px; color:#6c757d; margin-top:-10px;'>
            Your AI-powered companion for smart Quality Engineering
        </p>

        <div class='info-box' style='background:#f0f7ff; padding:18px; border-radius:12px; border-left:6px solid #4a90e2; margin-top:18px;'>
            <b>🎯 Purpose:</b>  
            AI-powered Quality Engineering assistant for test case creation, bug analysis, 
            and workflow extraction, powered by Amazon Bedrock and MCP tool servers.
        </div>
        """,
        unsafe_allow_html=True
    )

    st.markdown("<br>", unsafe_allow_html=True)

    # --- Three Feature Columns ---
    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown(
            """
            <div style='background:#fff; padding:20px; border-radius:14px; box-shadow:0 2px 8px rgba(0,0,0,0.06);'>
                <h3 style='text-align:center;'>📸 Screenshot Analysis</h3>
                <ul style='line-height:1.6;'>
                    <li>Identify UI elements</li>
                    <li>Extract user actions</li>
                    <li>Detect visual bugs</li>
                    <li>Map workflows</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col2:
        st.markdown(
            """
            <div style='background:#fff; padding:20px; border-radius:14px; box-shadow:0 2px 8px rgba(0,0,0,0.06);'>
                <h3 style='text-align:center;'>✍️ Test Generation</h3>
                <ul style='line-height:1.6;'>
                    <li>Positive test cases</li>
                    <li>Negative test cases</li>
                    <li>Edge scenarios</li>
                    <li>Regression suites</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col3:
        st.markdown(
            """
            <div style='background:#fff; padding:20px; border-radius:14px; box-shadow:0 2px 8px rgba(0,0,0,0.06);'>
                <h3 style='text-align:center;'>🐛 Bug Analysis</h3>
                <ul style='line-height:1.6;'>
                    <li>Visual bug detection</li>
                    <li>Bug pattern matching</li>
                    <li>Root cause hints</li>
                    <li>Severity assessment</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True
        )

    st.markdown("<br>", unsafe_allow_html=True)

    # --- Quick Start Guide ---
    st.markdown(
        """
        <h2 class='sub-header' style='margin-top:25px;'>🚀 Quick Start Guide</h2>

        <ol style='line-height:1.8; font-size:17px;'>
            <li><b>Check System Status</b> – Verify Bedrock model access and MCP servers</li>
            <li><b>Upload Training Data</b> – Add screenshots, test cases, Jira tickets</li>
            <li><b>Explore Features</b> – Try screenshot analysis or test generation</li>
            <li><b>Use Chat Assistant</b> – Ask application-specific questions</li>
        </ol>

        <div class='success-box' style='background:#e7fbe9; padding:18px; border-radius:12px; border-left:6px solid #28a745; margin-top:18px;'>
            <b>✅ Managed & Secure:</b> Inference runs in your own AWS account via Amazon Bedrock -
            no model hosting to maintain, and your data stays inside your AWS boundary.
            Connect MCP servers to let the assistant read live systems while it answers.
        </div>
        """,
        unsafe_allow_html=True
    )

    st.markdown("<br>", unsafe_allow_html=True)

    # --- Navigation Guide Table ---
    st.markdown("<h2 class='sub-header'>📊 Navigation Guide</h2>", unsafe_allow_html=True)

    nav_guide = """
    | Feature | Description |
    |---------|-------------|
    | **QE Pipeline** | Run a Jira story end to end: plan, agents, tools, validation, pull request |
    | **Screenshot Analyzer** | Analyze UI screenshots for elements, actions, and bugs |
    | **Test Case Generator** | Generate positive, negative, edge, and regression tests |
    | **Bug Analyzer** | Intelligent defect detection and bug reasoning |
    | **Workflow Extractor** | Convert screenshots into step-by-step workflows |
    | **Chat Assistant** | AI-powered Q&A + RAG search |
    | **MCP Tools** | Connect MCP servers and call their tools directly |
    | **Knowledge Layer** | Inspect and ingest the ten enterprise knowledge sources |
    | **Upload Data** | Add training data to improve LLM accuracy |
    | **System Status** | Check Bedrock model access, MCP servers and vector store |
    """

    st.markdown(nav_guide)


# ============================================================================
# QE Pipeline - runs a feature request end to end and renders live progress,
# per-agent output, tool transcripts, gate results and the generated PR.
# ============================================================================
elif page == "🚀 QE Pipeline":
    from orchestration.models import FeatureRequest
    from orchestration.pipeline import QEPipeline
    from orchestration.config import pipeline_config
    from orchestration.agents import describe_agents
    from orchestration.tools import tool_registry

    st.markdown("<h1 class='main-header'>🚀 QE Pipeline</h1>", unsafe_allow_html=True)

    st.write(
        "Run a feature request end to end: the planner breaks it into tasks, the "
        "specialized agents carry them out using the tool layer, the validation loop "
        "runs the quality gates and fixes what fails, and the run stops at a pull "
        "request for you to review."
    )

    # Show what the pipeline is configured to do before anyone runs it
    with st.expander("⚙️ Pipeline configuration", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            st.write(f"**Workspace:** `{pipeline_config.workspace}`")
            st.write(f"**Quality gates:** {', '.join(pipeline_config.gates())}")
            st.write(f"**Fix attempts:** {pipeline_config.max_fix_attempts}")
        with col2:
            st.write(f"**Pull request mode:** {pipeline_config.pull_request['mode']}")
            st.write(f"**Artifacts:** `{pipeline_config.artifacts_dir}`")
        st.write("**Configured suites:**")
        for suite in ["unit_tests", "api_tests", "playwright_tests", "lint"]:
            command = pipeline_config.command(suite)
            icon = "✅" if command else "⏭️"
            st.write(f"{icon} `{suite}`: {' '.join(command) if command else 'not configured - will be skipped'}")
        st.caption("Edit config/pipeline.json to change any of this.")

    with st.expander("🤖 Agents and tools", expanded=False):
        for agent in describe_agents():
            st.write(f"**{agent['role']}** — knowledge: {', '.join(agent['knowledge'])}")
            st.caption(f"tools: {', '.join(agent['tools'])}")
        st.write(f"**Registered tools:** {', '.join(tool_registry.names())}")

    # The feature request
    st.markdown("<h3 class='sub-header'>Feature request</h3>", unsafe_allow_html=True)

    col1, col2 = st.columns([3, 1])
    with col1:
        title = st.text_input("Title", placeholder="Patient search by medical record number")
    with col2:
        ticket = st.text_input("Ticket", placeholder="EHR-1423")

    description = st.text_area(
        "Description and acceptance criteria",
        height=180,
        placeholder=(
            "As a clinician I can search for a patient by MRN so that I can open the "
            "right chart quickly.\n\n"
            "Acceptance criteria:\n"
            "- An exact MRN match opens the patient chart directly\n"
            "- An unknown MRN shows 'no patient found' rather than an empty list\n"
            "- The search is audited"
        ),
    )

    col1, col2, col3 = st.columns(3)
    with col1:
        design_only = st.checkbox(
            "Design only",
            help="Run planning and the agents, but skip the validation loop and pull request",
        )
    with col2:
        make_pr = st.checkbox("Package a pull request", value=True, disabled=design_only)
    with col3:
        labels = st.text_input("Labels", placeholder="fhir, security")

    if st.button("▶️ Run pipeline", type="primary", disabled=not title):
        request = FeatureRequest(
            title=title,
            description=description,
            ticket_key=ticket or None,
            labels=[label.strip() for label in labels.split(",") if label.strip()],
        )

        # The pipeline reports progress through a callback rather than returning only
        # at the end. Lines accumulate in a list and the container is re-rendered on
        # each event, so a run that takes minutes shows what it is doing throughout.
        progress_box = st.container()
        lines = []

        def on_event(name, payload):
            """Append a readable line for each pipeline event."""
            if name == "plan_ready":
                lines.append(f"📋 **Plan:** {payload['tasks']} task(s) — {payload.get('rationale', '')}")
            elif name == "task_started":
                lines.append(f"🤖 **{payload['agent']}** — {payload['description'][:120]}")
            elif name == "task_completed":
                extra = f", wrote {len(payload['artifacts'])} file(s)" if payload["artifacts"] else ""
                lines.append(f"   ✅ done ({payload['tool_calls']} tool call(s){extra})")
            elif name == "task_failed":
                lines.append(f"   ❌ failed: {payload['error']}")
            elif name == "task_skipped":
                lines.append(f"   ⏭️ skipped — a dependency did not complete")
            elif name == "validation_started":
                lines.append(f"🔁 **Validation:** {', '.join(payload['gates'])}")
            elif name == "validation_pass":
                status = "passed" if payload["passed"] else "failed"
                lines.append(f"   pass {payload['iteration']}: **{status}**")
                for gate in payload["gates"]:
                    icon = {"passed": "✅", "failed": "❌", "skipped": "⏭️", "error": "⚠️"}.get(gate["status"], "•")
                    lines.append(f"      {icon} {gate['summary']}")
            elif name == "gates_passed":
                lines.append(f"✅ **All quality gates passed** after {payload['passes']} pass(es)")
            elif name == "gates_failed":
                lines.append(f"❌ **Quality gates failed:** {', '.join(payload['failing'])}")
            elif name == "pull_request":
                if payload.get("created"):
                    lines.append(f"📦 **Pull request prepared** on `{payload['branch']}`")
                else:
                    lines.append(f"📦 No pull request: {payload.get('reason') or payload.get('error')}")
            progress_box.markdown("\n\n".join(lines))

        with st.spinner("Running the pipeline..."):
            try:
                run = QEPipeline().run(
                    request,
                    skip_validation=design_only,
                    create_pull_request=make_pr and not design_only,
                    on_event=on_event,
                )
                st.session_state.last_run = run
            except Exception as e:
                # A failed run is reported in the UI rather than crashing the page -
                # the traceback is in the logs, and the user keeps their input
                st.error(f"Pipeline failed: {e}")
                st.session_state.last_run = None

    # The run is read back from session state rather than from the variable above, so
    # the results stay on screen through later reruns (expanding a section, scrolling)
    run = st.session_state.get("last_run")
    if run:
        st.divider()

        if run.succeeded:
            st.success(f"Run `{run.id}` finished — awaiting engineer review")
        else:
            st.error(f"Run `{run.id}` stopped at stage: {run.stage.value}")

        for error in run.errors:
            st.warning(error)

        # What each agent produced
        st.markdown("<h3 class='sub-header'>Agent output</h3>", unsafe_allow_html=True)
        for task in (run.plan.tasks if run.plan else []):
            result = run.results.get(task.id)
            icon = {"completed": "✅", "failed": "❌", "skipped": "⏭️", "pending": "⏳"}.get(task.status.value, "•")
            with st.expander(f"{icon} {task.agent.value} — {task.description[:90]}"):
                if result and result.output:
                    st.markdown(result.output)
                elif result and result.error:
                    st.error(result.error)
                else:
                    st.write("No output — this task did not run.")

                if result and result.tool_calls:
                    st.caption(f"{len(result.tool_calls)} tool call(s)")
                    for call in result.tool_calls:
                        tool_icon = "✅" if call.status == "success" else "❌"
                        st.write(f"{tool_icon} `{call.tool}`")
                        st.code(json.dumps(call.arguments, indent=2, default=str)[:600], language="json")
                        st.text(call.output[:1200])

        # The gate results
        if run.validations:
            st.markdown("<h3 class='sub-header'>Quality gates</h3>", unsafe_allow_html=True)
            final = run.validations[-1]
            for gate in final.gates:
                icon = {"passed": "✅", "failed": "❌", "skipped": "⏭️", "error": "⚠️"}.get(gate.status.value, "•")
                st.write(f"{icon} **{gate.name}** — {gate.summary}")
                if gate.blocking and gate.details:
                    with st.expander(f"Output from {gate.name}"):
                        st.code(gate.details[:4000])
            if len(run.validations) > 1:
                st.caption(f"Reached this state after {len(run.validations) - 1} fix cycle(s).")

        # The packaged pull request
        if run.pull_request and run.pull_request.get("created"):
            st.markdown("<h3 class='sub-header'>Pull request</h3>", unsafe_allow_html=True)
            st.write(f"**Branch:** `{run.pull_request['branch']}` onto `{run.pull_request['base_branch']}`")
            st.write(f"**Patch:** `{run.pull_request['patch_file']}`")
            st.write(f"**Changed files:** {', '.join(run.pull_request.get('changed_files', [])) or 'none'}")
            with st.expander("Pull request description"):
                st.markdown(QEPipeline().build_pr_description(run))
            st.info("The pipeline stops here by design — a human reviews and merges.")


# ============================================================================
# Knowledge Layer - inspect document counts per source, ingest a directory,
# and search across sources to see what the agents will actually find.
# ============================================================================
elif page == "📚 Knowledge Layer":
    from knowledge.enterprise_knowledge import enterprise_knowledge

    st.markdown("<h1 class='main-header'>📚 Enterprise Knowledge Layer</h1>", unsafe_allow_html=True)

    st.write(
        "Everything the agents reason over. Each source is a separate collection, so a "
        "task can search just the API specs or just the historical bugs instead of "
        "everything at once."
    )

    # Current contents of every source
    rows = enterprise_knowledge.stats()
    total = sum(row["count"] for row in rows)

    st.metric("Total documents indexed", total)

    st.markdown("<h3 class='sub-header'>Sources</h3>", unsafe_allow_html=True)
    for row in rows:
        col1, col2, col3 = st.columns([2, 1, 3])
        with col1:
            icon = "🟢" if row["count"] else "⚪"
            st.write(f"{icon} **{row['label']}**")
            st.caption(f"`{row['key']}`")
        with col2:
            st.write(f"{row['count']} docs")
        with col3:
            st.caption(row["purpose"])
            st.caption(f"from `{row['default_dir']}`")

    # Ingest from disk
    st.markdown("<h3 class='sub-header'>Ingest</h3>", unsafe_allow_html=True)
    col1, col2 = st.columns([1, 2])
    with col1:
        source_key = st.selectbox("Source", sorted(enterprise_knowledge.sources))
    with col2:
        directory = st.text_input(
            "Directory",
            value=enterprise_knowledge.get_source(source_key).default_dir,
            help="Point this at the real repository for the code sources",
        )

    if st.button("📥 Ingest directory"):
        with st.spinner(f"Reading {directory}..."):
            try:
                result = enterprise_knowledge.ingest_directory(source_key, directory)
                if result.get("error"):
                    st.warning(f"{result['error']}: {result['directory']}")
                else:
                    st.success(f"Ingested {result['files']} file(s) as {result['chunks']} chunk(s)")
                for skipped in result.get("skipped", []):
                    st.caption(f"skipped {skipped}")
            except Exception as e:
                st.error(f"Ingestion failed: {e}")

    # Search across the layer
    st.markdown("<h3 class='sub-header'>Search</h3>", unsafe_allow_html=True)
    query = st.text_input("Query", placeholder="patient MRN validation rules")
    selected = st.multiselect(
        "Limit to sources",
        sorted(enterprise_knowledge.sources),
        help="Leave empty to search every source",
    )

    if query:
        with st.spinner("Searching..."):
            hits = enterprise_knowledge.search(query, selected or None)

        if not hits:
            st.info("No matches above the similarity threshold.")
        for hit in hits[:20]:
            origin = hit["metadata"].get("file_path") or hit["metadata"].get("file_name", "")
            with st.expander(f"{hit['source']} — {hit['similarity']:.0%} — {origin}"):
                st.text(hit["document"][:3000])


# ============================================================================
# Screenshot Analyzer - vision analysis of an uploaded image.
# ============================================================================
elif page == "📸 Screenshot Analyzer":
    from services.screenshot_analyzer import screenshot_analyzer
    
    st.markdown("<h1 class='main-header'>📸 Screenshot Analyzer</h1>", unsafe_allow_html=True)
    
    st.write("Upload a screenshot to analyze UI elements, identify actions, and detect potential bugs.")
    
    uploaded_file = st.file_uploader("Choose a screenshot", type=["png", "jpg", "jpeg"])
    
    if uploaded_file is not None:
        # Save uploaded file temporarily
        temp_path = Path(f"temp_{uploaded_file.name}")
        with open(temp_path, "wb") as f:
            f.write(uploaded_file.getbuffer())
        
        # Display screenshot
        st.image(uploaded_file, caption="Uploaded Screenshot", use_container_width=True)
        
        # Analysis options
        col1, col2 = st.columns(2)
        with col1:
            page_name = st.text_input("Page Name (optional)", "Page Analysis")
        with col2:
            analysis_type = st.selectbox(
                "Analysis Type",
                ["Comprehensive", "UI Elements", "Workflow", "Bug Detection"]
            )
        
        if st.button("🔍 Analyze Screenshot", type="primary"):
            with st.spinner("Analyzing screenshot with AI..."):
                try:
                    analysis_mapping = {
                        "Comprehensive": "comprehensive",
                        "UI Elements": "ui_elements",
                        "Workflow": "workflow",
                        "Bug Detection": "bugs"
                    }
                    
                    result = screenshot_analyzer.analyze_screenshot(
                        str(temp_path),
                        analysis_type=analysis_mapping[analysis_type]
                    )
                    
                    st.success("Analysis complete!")
                    
                    # Display results
                    st.markdown("<h2 class='sub-header'>Analysis Results</h2>", unsafe_allow_html=True)
                    st.markdown(result["analysis"])
                    
                    # Additional detailed analyses
                    if analysis_type == "Comprehensive":
                        with st.expander("🎯 Detailed UI Elements"):
                            ui_result = screenshot_analyzer.extract_ui_elements(str(temp_path))
                            st.markdown(ui_result["ui_elements"])
                        
                        with st.expander("⚡ User Actions"):
                            actions_result = screenshot_analyzer.identify_page_actions(str(temp_path))
                            st.markdown(actions_result["actions"])
                        
                        with st.expander("🐛 Potential Bugs"):
                            bugs_result = screenshot_analyzer.detect_visual_bugs(str(temp_path))
                            st.markdown(bugs_result["bugs_detected"])
                    
                except Exception as e:
                    st.error(f"Error analyzing screenshot: {e}")
                    logger.error(f"Screenshot analysis error: {e}")
                finally:
                    # Clean up temp file
                    if temp_path.exists():
                        temp_path.unlink()

# ============================================================================
# Test Case Generator - scenarios from a description or from a screenshot.
# ============================================================================
elif page == "✍️ Test Case Generator":
    from services.test_case_generator import test_case_generator
    
    st.markdown("<h1 class='main-header'>✍️ Test Case Generator</h1>", unsafe_allow_html=True)
    
    st.write("Generate comprehensive test cases for your features.")
    
    # Input method selection
    input_method = st.radio(
        "Input Method",
        ["Feature Description", "Screenshot-based"]
    )
    
    if input_method == "Feature Description":
        feature_description = st.text_area(
            "Feature Description",
            placeholder="Describe the feature to test (e.g., 'Patient registration form with fields for name, DOB, gender, and address')",
            height=150
        )
        
        test_types = st.multiselect(
            "Test Types to Generate",
            ["Positive", "Negative", "Edge Case"],
            default=["Positive", "Negative"]
        )
        
        use_rag = st.checkbox("Use RAG (retrieve similar test cases)", value=True)
        
        if st.button("✨ Generate Test Cases", type="primary"):
            if feature_description:
                with st.spinner("Generating test cases..."):
                    try:
                        test_types_lower = [t.lower().replace(" case", "") for t in test_types]
                        
                        results = test_case_generator.generate_test_cases(
                            feature_description=feature_description,
                            test_types=test_types_lower,
                            use_rag=use_rag
                        )
                        
                        st.success("Test cases generated!")
                        
                        # Display test cases by type
                        for test_type in test_types_lower:
                            if test_type in results["test_cases"]:
                                st.markdown(f"<h3 class='sub-header'>{test_type.title()} Test Cases</h3>", unsafe_allow_html=True)
                                st.markdown(results["test_cases"][test_type])
                                st.divider()
                        
                    except Exception as e:
                        st.error(f"Error generating test cases: {e}")
                        logger.error(f"Test case generation error: {e}")
            else:
                st.warning("Please enter a feature description")
    
    else:  # Screenshot-based
        uploaded_file = st.file_uploader("Upload Screenshot", type=["png", "jpg", "jpeg"])
        page_name = st.text_input("Page Name", "Application Page")
        
        if uploaded_file is not None:
            st.image(uploaded_file, caption="Screenshot", use_container_width=True)
            
            if st.button("✨ Generate Test Cases from Screenshot", type="primary"):
                with st.spinner("Analyzing screenshot and generating test cases..."):
                    try:
                        temp_path = Path(f"temp_{uploaded_file.name}")
                        with open(temp_path, "wb") as f:
                            f.write(uploaded_file.getbuffer())
                        
                        results = test_case_generator.generate_from_screenshot(
                            str(temp_path),
                            page_name=page_name
                        )
                        
                        st.success("Test cases generated!")
                        
                        with st.expander("📸 Screenshot Analysis"):
                            st.markdown(results["screenshot_analysis"])
                        
                        st.markdown("<h3 class='sub-header'>Generated Test Cases</h3>", unsafe_allow_html=True)
                        st.markdown(results["test_cases"])
                        
                        if temp_path.exists():
                            temp_path.unlink()
                        
                    except Exception as e:
                        st.error(f"Error: {e}")
                        logger.error(f"Error: {e}")

# ============================================================================
# Bug Analyzer - visual defects, pattern matching against history, severity.
# ============================================================================
elif page == "🐛 Bug Analyzer":
    from services.bug_analyzer import bug_analyzer
    
    st.markdown("<h1 class='main-header'>🐛 Bug Analyzer</h1>", unsafe_allow_html=True)
    
    analysis_mode = st.radio("Analysis Mode", ["Screenshot Analysis", "Bug Pattern Analysis", "Severity Assessment"])
    
    if analysis_mode == "Screenshot Analysis":
        st.write("Upload a screenshot to detect visual bugs and defects.")
        
        uploaded_file = st.file_uploader("Upload Screenshot", type=["png", "jpg", "jpeg"])
        page_name = st.text_input("Page Name", "Application Page")
        
        if uploaded_file is not None:
            st.image(uploaded_file, caption="Screenshot", use_container_width=True)
            
            if st.button("🔍 Analyze for Bugs", type="primary"):
                with st.spinner("Analyzing screenshot for bugs..."):
                    try:
                        temp_path = Path(f"temp_{uploaded_file.name}")
                        with open(temp_path, "wb") as f:
                            f.write(uploaded_file.getbuffer())
                        
                        results = bug_analyzer.analyze_screenshot_for_bugs(
                            str(temp_path),
                            page_name=page_name
                        )
                        
                        st.success("Analysis complete!")
                        
                        st.markdown("<h3 class='sub-header'>Detailed Bug Analysis</h3>", unsafe_allow_html=True)
                        st.markdown(results["detailed_analysis"])
                        
                        if results.get("similar_historical_bugs"):
                            with st.expander("📊 Similar Historical Bugs"):
                                for bug in results["similar_historical_bugs"]:
                                    st.write(f"**Similarity:** {bug['similarity']:.2%}")
                                    st.write(bug["document"][:300])
                                    st.divider()
                        
                        if temp_path.exists():
                            temp_path.unlink()
                        
                    except Exception as e:
                        st.error(f"Error: {e}")
    
    elif analysis_mode == "Bug Pattern Analysis":
        st.write("Analyze bug patterns and find similar historical issues.")
        
        bug_description = st.text_area(
            "Bug Description",
            placeholder="Describe the bug in detail...",
            height=150
        )
        
        include_root_cause = st.checkbox("Include Root Cause Analysis", value=True)
        
        if st.button("🔍 Analyze Bug Pattern", type="primary"):
            if bug_description:
                with st.spinner("Analyzing bug pattern..."):
                    try:
                        results = bug_analyzer.analyze_bug_pattern(
                            bug_description,
                            include_root_cause=include_root_cause
                        )
                        
                        st.success("Analysis complete!")
                        
                        st.markdown("<h3 class='sub-header'>Pattern Analysis</h3>", unsafe_allow_html=True)
                        st.markdown(results["pattern_analysis"])
                        
                        if include_root_cause:
                            with st.expander("🔬 Root Cause Analysis"):
                                st.markdown(results["root_cause_analysis"])
                        
                        if results.get("similar_bugs"):
                            with st.expander("📊 Similar Historical Bugs"):
                                for bug in results["similar_bugs"]:
                                    st.write(f"**Collection:** {bug['collection']}")
                                    st.write(f"**Similarity:** {bug['similarity']:.2%}")
                                    st.write(bug["content"])
                                    st.divider()
                    
                    except Exception as e:
                        st.error(f"Error: {e}")
            else:
                st.warning("Please enter a bug description")
    
    else:  # Severity Assessment
        st.write("Assess bug severity and priority.")
        
        bug_description = st.text_area("Bug Description", height=150)
        
        if st.button("📊 Assess Severity", type="primary"):
            if bug_description:
                with st.spinner("Assessing severity..."):
                    try:
                        results = bug_analyzer.assess_severity(bug_description)
                        
                        st.success("Assessment complete!")
                        st.markdown(results["assessment"])
                    
                    except Exception as e:
                        st.error(f"Error: {e}")
            else:
                st.warning("Please enter a bug description")

# ============================================================================
# Workflow Extractor - end-to-end journeys from screenshots or the knowledge base.
# ============================================================================
elif page == "🔄 Workflow Extractor":
    from services.workflow_extractor import workflow_extractor
    
    st.markdown("<h1 class='main-header'>🔄 Workflow Extractor</h1>", unsafe_allow_html=True)
    
    extraction_mode = st.radio("Extraction Mode", ["Single Screenshot", "Context-based Query"])
    
    if extraction_mode == "Single Screenshot":
        uploaded_file = st.file_uploader("Upload Screenshot", type=["png", "jpg", "jpeg"])
        page_name = st.text_input("Page Name", "Application Page")
        
        if uploaded_file is not None:
            st.image(uploaded_file, caption="Screenshot", use_container_width=True)
            
            if st.button("🔄 Extract Workflows", type="primary"):
                with st.spinner("Extracting workflows..."):
                    try:
                        temp_path = Path(f"temp_{uploaded_file.name}")
                        with open(temp_path, "wb") as f:
                            f.write(uploaded_file.getbuffer())
                        
                        results = workflow_extractor.extract_from_screenshot(
                            str(temp_path),
                            page_name=page_name
                        )
                        
                        st.success("Workflows extracted!")
                        st.markdown(results["workflows"])
                        
                        if temp_path.exists():
                            temp_path.unlink()
                    
                    except Exception as e:
                        st.error(f"Error: {e}")
    
    else:  # Context-based
        query = st.text_input("Workflow Query", placeholder="e.g., 'patient registration workflow'")
        
        if st.button("🔍 Search Workflows", type="primary"):
            if query:
                with st.spinner("Searching knowledge base..."):
                    try:
                        results = workflow_extractor.extract_from_context(query)
                        
                        st.success("Workflows found!")
                        st.markdown(results["workflows"])
                        
                        if results.get("sources"):
                            with st.expander("📚 Sources"):
                                for src in results["sources"][:3]:
                                    st.write(f"**Collection:** {src['collection']}")
                                    st.write(f"**Similarity:** {src['similarity']:.2%}")
                                    st.write(src["document"][:200])
                                    st.divider()
                    
                    except Exception as e:
                        st.error(f"Error: {e}")
            else:
                st.warning("Please enter a workflow query")

# ============================================================================
# Chat Assistant - RAG question answering, optionally with live MCP tools.
# ============================================================================
elif page == "💬 Chat Assistant":
    from core.rag_pipeline import rag_pipeline
    
    st.markdown("<h1 class='main-header'>💬 Chat Assistant</h1>", unsafe_allow_html=True)
    
    from core.mcp_client import mcp_manager
    from core.agent import tool_agent
    
    st.write("Ask questions about your application, test cases, or bugs.")
    
    # Offer the MCP tool path when tool servers are connected
    use_tools = False
    if settings.mcp_enabled:
        if tool_agent.available:
            use_tools = st.toggle(
                "🔌 Use live MCP tools",
                value=True,
                help=(
                    "Let the model query the connected MCP servers "
                    f"({len(mcp_manager.list_tools())} tools available) while answering."
                ),
            )
        else:
            st.info("MCP is enabled but no servers are connected. Connect them on the MCP Tools page.")
    
    # Chat history has to live in session state: a local list would be rebuilt empty
    # on every rerun, which happens on every message
    if "messages" not in st.session_state:
        st.session_state.messages = []
    
    # Replay the whole history on each rerun - Streamlit redraws from scratch
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    
    # Chat input
    if prompt := st.chat_input("Ask a question..."):
        # Add user message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # Get AI response
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    response = rag_pipeline.query(prompt, use_tools=use_tools)
                    
                    st.markdown(response["answer"])
                    
                    # Show what the model actually ran against the live systems
                    if response.get("tool_calls"):
                        with st.expander(f"🔌 Tool calls ({len(response['tool_calls'])})"):
                            for call in response["tool_calls"]:
                                icon = "✅" if call["status"] == "success" else "❌"
                                st.write(f"{icon} **{call['tool']}**")
                                st.code(json.dumps(call["arguments"], indent=2), language="json")
                                st.text(call["output"][:2000])
                                st.divider()
                    
                    if response.get("sources"):
                        with st.expander("📚 Sources"):
                            for src in response["sources"][:3]:
                                st.write(f"**Collection:** {src['collection']}")
                                st.write(f"**Similarity:** {src['similarity']:.2%}")
                                st.write(src["document"][:200])
                                st.divider()
                    
                    # Add assistant response
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": response["answer"]
                    })
                
                except Exception as e:
                    error_msg = f"Error: {e}"
                    st.error(error_msg)
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": error_msg
                    })

# ============================================================================
# MCP Tools - connect tool servers, browse their tools, invoke one by hand.
# ============================================================================
elif page == "🔌 MCP Tools":
    from core.mcp_client import mcp_manager
    
    st.markdown("<h1 class='main-header'>🔌 MCP Tools</h1>", unsafe_allow_html=True)
    
    st.write(
        "The Model Context Protocol lets this assistant call out to external tool "
        "servers - databases, file systems, issue trackers - while it answers. "
        "Servers are declared in `config/mcp_servers.json`."
    )
    
    # MCP has to be switched on in .env before anything can connect
    if not settings.mcp_enabled:
        st.warning("MCP is disabled. Set `MCP_ENABLED=true` in your .env file and restart the app.")
    
    # Connection controls
    col1, col2, col3 = st.columns([1, 1, 2])
    
    with col1:
        if st.button("🔗 Connect", disabled=not settings.mcp_enabled, use_container_width=True):
            with st.spinner("Connecting to MCP servers..."):
                try:
                    mcp_manager.start()
                    st.success("Connection attempt finished")
                except Exception as e:
                    st.error(f"Could not start MCP: {e}")
    
    with col2:
        if st.button("🔌 Disconnect", disabled=not mcp_manager.connected, use_container_width=True):
            mcp_manager.stop()
            st.info("Disconnected")
    
    # status() reports every CONFIGURED server, not just the connected ones, so a
    # server that failed to start is visible with its error rather than simply absent
    status = mcp_manager.status()
    
    st.markdown("<h3 class='sub-header'>Servers</h3>", unsafe_allow_html=True)
    
    if not status["servers"]:
        st.info(f"No enabled servers found in {status['config_path']}")
    else:
        for name, server in status["servers"].items():
            icon = "🟢" if server["connected"] else "🔴"
            with st.expander(f"{icon} {name} ({server['transport']})", expanded=not server["connected"]):
                if server["connected"]:
                    st.write(f"**Tools:** {', '.join(server['tools']) or 'none'}")
                elif server["error"]:
                    st.error(server["error"])
                else:
                    st.write("Not connected yet.")
    
    # Tool browser and manual invocation
    tools = mcp_manager.list_tools()
    
    if tools:
        st.markdown("<h3 class='sub-header'>Try a tool</h3>", unsafe_allow_html=True)
        
        tool_names = [tool.qualified_name for tool in tools]
        selected = st.selectbox("Tool", tool_names)
        tool = next(t for t in tools if t.qualified_name == selected)
        
        st.caption(tool.description)
        
        # Show the schema so the user knows what arguments to supply
        with st.expander("Input schema"):
            st.code(json.dumps(tool.input_schema, indent=2), language="json")
        
        arguments = st.text_area("Arguments (JSON)", value="{}", height=120)
        
        if st.button("▶️ Run tool"):
            try:
                parsed = json.loads(arguments)
            except json.JSONDecodeError as e:
                st.error(f"Arguments must be valid JSON: {e}")
            else:
                with st.spinner(f"Calling {selected}..."):
                    try:
                        result = mcp_manager.call_tool(selected, parsed)
                        st.success("Tool call succeeded")
                        st.text(result)
                    except Exception as e:
                        st.error(f"Tool call failed: {e}")
    
    # Point the user at the other half of the integration
    st.markdown("<h3 class='sub-header'>Expose this assistant over MCP</h3>", unsafe_allow_html=True)
    st.write(
        "This system is also an MCP *server*. Run `python -m mcp_server.qe_server` to let "
        "Claude Desktop, Cursor or any MCP client search the knowledge base, generate test "
        "cases and analyse screenshots. See `docs/mcp_integration.md` for the client config."
    )


# ============================================================================
# Upload Data - add screenshots, test cases or Jira tickets to the knowledge base.
# ============================================================================
elif page == "📤 Upload Data":
    st.markdown("<h1 class='main-header'>📤 Upload Training Data</h1>", unsafe_allow_html=True)
    
    st.write("Upload additional screenshots, test cases, or Jira tickets to enhance the AI's knowledge base.")
    
    upload_type = st.selectbox("Data Type", ["Screenshots", "Test Cases (JSON)", "Jira Tickets (JSON)"])
    
    if upload_type == "Screenshots":
        uploaded_files = st.file_uploader("Upload Screenshots", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
        
        if uploaded_files and st.button("💾 Upload and Process", type="primary"):
            with st.spinner(f"Processing {len(uploaded_files)} screenshots..."):
                try:
                    from training.ingest_screenshots import ingest_screenshots
                    from services.screenshot_analyzer import screenshot_analyzer
                    from core.vector_store import vector_store
                    
                    # Save files and process
                    screenshots_dir = Path("data/screenshots")
                    screenshots_dir.mkdir(parents=True, exist_ok=True)
                    
                    for uploaded_file in uploaded_files:
                        file_path = screenshots_dir / uploaded_file.name
                        with open(file_path, "wb") as f:
                            f.write(uploaded_file.getbuffer())
                    
                    # Ingest
                    result = ingest_screenshots()
                    
                    if result["success"]:
                        st.success(f"✅ Successfully processed {result['count']} screenshots!")
                    else:
                        st.warning("Some issues occurred during processing")
                
                except Exception as e:
                    st.error(f"Error: {e}")
    
    elif upload_type in ["Test Cases (JSON)", "Jira Tickets (JSON)"]:
        uploaded_file = st.file_uploader("Upload JSON File", type=["json"])
        
        if uploaded_file and st.button("💾 Upload and Process", type="primary"):
            with st.spinner("Processing data..."):
                try:
                    if "Test Cases" in upload_type:
                        from training.ingest_testcases import ingest_test_cases
                        
                        # Save file
                        file_path = Path("data/test_cases") / uploaded_file.name
                        file_path.parent.mkdir(parents=True, exist_ok=True)
                        with open(file_path, "wb") as f:
                            f.write(uploaded_file.getbuffer())
                        
                        result = ingest_test_cases()
                    else:
                        from training.ingest_jira import ingest_jira_tickets
                        
                        # Save file
                        file_path = Path("data/jira_tickets") / uploaded_file.name
                        file_path.parent.mkdir(parents=True, exist_ok=True)
                        with open(file_path, "wb") as f:
                            f.write(uploaded_file.getbuffer())
                        
                        result = ingest_jira_tickets()
                    
                    if result["success"]:
                        st.success(f"✅ Successfully processed {result['count']} items!")
                
                except Exception as e:
                    st.error(f"Error: {e}")

# ============================================================================
# System Status - Bedrock model access, a live invocation check, MCP state
# and vector store counts.
# ============================================================================
elif page == "⚙️ System Status":
    from core.bedrock_client import bedrock_client
    from core.mcp_client import mcp_manager
    from core.vector_store import vector_store
    
    st.markdown("<h1 class='main-header'>⚙️ System Status</h1>", unsafe_allow_html=True)
    
    # Bedrock Model Status
    st.markdown("<h3 class='sub-header'>☁️ Amazon Bedrock Models</h3>", unsafe_allow_html=True)
    
    try:
        model_status = bedrock_client.check_models()
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            status_icon = "✅" if model_status["vision"] else "❌"
            st.metric("Vision Model", f"{status_icon} {bedrock_client.vision_model}")
        
        with col2:
            status_icon = "✅" if model_status["text"] else "❌"
            st.metric("Text Model", f"{status_icon} {bedrock_client.text_model}")
        
        with col3:
            status_icon = "✅" if model_status["embed"] else "❌"
            st.metric("Embed Model", f"{status_icon} {bedrock_client.embed_model}")
        
        if model_status["all_available"]:
            st.success(f"✅ All models are available in {settings.aws_region}!")
        else:
            st.error(
                "❌ Some configured models are not available to this account. Enable model "
                f"access in the Bedrock console for {settings.aws_region}, or update the "
                "model IDs in your .env file."
            )
            if model_status.get("error"):
                st.caption(model_status["error"])
        
        # Listing a model is not the same as being allowed to invoke it: the model
        # catalogue is account-wide, while invocation is gated by IAM and by the
        # per-region model access settings. This button makes a real one-token call
        # against each configured model, which is the only conclusive check.
        if st.button("🔍 Run live access check"):
            with st.spinner("Calling each model..."):
                report = bedrock_client.verify_access()
            for capability, outcome in report.items():
                if outcome is True:
                    st.success(f"{capability}: invocation succeeded")
                else:
                    st.error(f"{capability}: {outcome}")
        
        # Help the user pick a working model ID when the configured one is wrong
        with st.expander("Model IDs available to this account"):
            available = bedrock_client.available_model_ids()
            st.write(f"{len(available)} model IDs and inference profiles found.")
            st.code("\n".join(available) or "(none)")
    
    except Exception as e:
        st.error(f"Error checking Bedrock status: {e}")
    
    # MCP Server Status
    st.markdown("<h3 class='sub-header'>🔌 MCP Servers</h3>", unsafe_allow_html=True)
    
    try:
        mcp_status = mcp_manager.status()
        
        if not mcp_status["enabled"]:
            st.info("MCP is disabled (set MCP_ENABLED=true in .env to enable it).")
        elif not mcp_status["servers"]:
            st.warning(f"MCP is enabled but no servers are configured in {mcp_status['config_path']}.")
        else:
            for name, server in mcp_status["servers"].items():
                icon = "🟢" if server["connected"] else "🔴"
                label = "connected" if server["connected"] else (server["error"] or "not connected")
                st.write(f"{icon} **{name}** ({server['transport']}) - {label}")
            st.write(f"**Tools exposed to the model:** {len(mcp_status['tools'])}")
    
    except Exception as e:
        st.error(f"Error checking MCP status: {e}")
    
    # Vector Store Status
    st.markdown("<h3 class='sub-header'>📊 Vector Store Collections</h3>", unsafe_allow_html=True)
    
    try:
        collections = ["screenshots", "test_cases", "jira_tickets", "requirements"]
        
        col1, col2, col3, col4 = st.columns(4)
        
        for idx, collection in enumerate(collections):
            stats = vector_store.get_collection_stats(collection)
            
            with [col1, col2, col3, col4][idx]:
                st.metric(
                    collection.replace("_", " ").title(),
                    stats["count"],
                    "documents"
                )
    
    except Exception as e:
        st.error(f"Error checking vector store: {e}")
    
    # System Information
    st.markdown("<h3 class='sub-header'>ℹ️ System Information</h3>", unsafe_allow_html=True)
    
    st.write(f"**Application Name:** {settings.app_name}")
    st.write(f"**Version:** {settings.app_version}")
    st.write(f"**AWS Region:** {settings.aws_region}")
    st.write(f"**AWS Profile:** {settings.aws_profile or 'default credential chain'}")
    st.write(f"**Embedding Dimensions:** {settings.bedrock_embed_dimensions}")
    st.write(f"**MCP Enabled:** {settings.mcp_enabled}")
    st.write(f"**ChromaDB Path:** {settings.chroma_persist_dir}")

