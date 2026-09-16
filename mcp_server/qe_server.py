"""MCP server that exposes the QE AI Assistant's capabilities to any MCP client.

This is the other half of the MCP integration: `core/mcp_client.py` lets this
application *call* tools, while this module lets Claude Desktop, Cursor or any other
MCP client call *into* the QE knowledge base, test case generator and bug analyser.

Run it with:
    python -m mcp_server.qe_server
"""
# Import json to render structured results as text for the model
import json
# Import sys so the project root can be added to the import path
import sys
# Import typing helpers for readable signatures
from typing import List, Optional
# Import Path for path handling
from pathlib import Path

# Make sure the project root is importable when this module is run directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Import the MCP server framework. The class was renamed from FastMCP to
# MCPServer in MCP SDK 2.0, so support both generations of the SDK.
try:  # noqa: E402
    from mcp.server.mcpserver import MCPServer as MCPServerClass  # SDK 2.x
except ImportError:  # pragma: no cover - only hit on SDK 1.x
    from mcp.server.fastmcp import FastMCP as MCPServerClass  # SDK 1.x
# Import application settings
from config.settings import settings  # noqa: E402
# Import the shared logger factory
from utils.logger import get_logger  # noqa: E402

# Create a logger bound to this module
logger = get_logger(__name__)

# Create the MCP server that will host the QE tools
mcp = MCPServerClass("qe-ai-assistant")


@mcp.tool()
def search_knowledge_base(
    query: str,  # What to look for
    collections: Optional[List[str]] = None,  # Optional collections to search
    top_k: int = 5  # How many results to return per collection
) -> str:
    """Search the QE knowledge base (screenshots, test cases, Jira tickets, requirements).

    Use this to find what the team already knows about a feature before writing new
    tests or triaging a defect.
    """
    # Import lazily so starting the server never loads the models unnecessarily
    from core.rag_pipeline import rag_pipeline

    # Retrieve the matching documents without generating an answer
    context = rag_pipeline.retrieve_context(query, collections, n_results=top_k)

    # Nothing matched - say so plainly rather than returning an empty structure
    if not context["sources"]:
        return f"No documents in the knowledge base matched '{query}'."

    # Render each hit with its collection and similarity score
    lines = [f"Found {len(context['sources'])} result(s) for '{query}':", ""]
    for source in context["sources"]:
        lines.append(f"--- {source['collection']} (similarity {source['similarity']:.0%}) ---")
        lines.append(source["document"])
        lines.append("")

    return "\n".join(lines)


@mcp.tool()
def ask_qe_assistant(query: str) -> str:
    """Ask the QE assistant a question, answered from the knowledge base with RAG.

    Use this for judgement questions ("what should we regression test after changing
    the patient search?") rather than raw document lookup.
    """
    # Import lazily to keep server start-up fast
    from core.rag_pipeline import rag_pipeline

    # Run the full retrieve-then-generate pipeline
    result = rag_pipeline.query(query)
    return result["answer"]


@mcp.tool()
def generate_test_cases(
    feature_description: str,  # The feature to cover
    test_types: Optional[List[str]] = None,  # positive / negative / edge
    use_rag: bool = True  # Whether to ground generation in the knowledge base
) -> str:
    """Generate positive, negative and edge-case test scenarios for a feature.

    Returns the generated test cases as text, grounded in the QE knowledge base when
    use_rag is true.
    """
    # Import lazily so the vector store is only opened when needed
    from services.test_case_generator import test_case_generator

    # Generate the requested categories of test case
    result = test_case_generator.generate_test_cases(
        feature_description=feature_description,
        test_types=test_types,
        use_rag=use_rag,
    )
    # The service returns a structured dictionary - render it for the model
    return json.dumps(result, indent=2, default=str)


@mcp.tool()
def analyze_bug(
    bug_description: str,  # The observed defect
    include_root_cause: bool = True  # Whether to also perform root cause analysis
) -> str:
    """Analyse a bug report: match it against past defects and suggest a root cause."""
    # Import lazily to avoid loading the analyser at start-up
    from services.bug_analyzer import bug_analyzer

    # Run pattern matching against the Jira history in the knowledge base
    result = bug_analyzer.analyze_bug_pattern(
        bug_description=bug_description,
        include_root_cause=include_root_cause,
    )
    return json.dumps(result, indent=2, default=str)


@mcp.tool()
def extract_workflow(query: str) -> str:
    """Extract an end-to-end user workflow from the knowledge base for a given area."""
    # Import lazily to keep the import graph shallow
    from services.workflow_extractor import workflow_extractor

    # Build the workflow from whatever context the knowledge base holds
    result = workflow_extractor.extract_from_context(query)
    return json.dumps(result, indent=2, default=str)


@mcp.tool()
def analyze_screenshot(
    image_path: str,  # Path to a screenshot on the machine running this server
    analysis_type: str = "comprehensive"  # comprehensive / elements / actions / bugs
) -> str:
    """Analyse an application screenshot with the Bedrock vision model.

    analysis_type selects what to look for: "comprehensive" for a full description,
    "elements" for UI controls, "actions" for available user actions, or "bugs" for
    visual defects.
    """
    # Import lazily so vision dependencies load only when used
    from services.screenshot_analyzer import screenshot_analyzer

    # Reject missing files before spending a model call on them
    if not Path(image_path).exists():
        return f"No screenshot found at {image_path}"

    # Route to the analyser method matching the requested analysis type
    if analysis_type == "elements":
        result = screenshot_analyzer.extract_ui_elements(image_path)
    elif analysis_type == "actions":
        result = screenshot_analyzer.identify_page_actions(image_path)
    elif analysis_type == "bugs":
        result = screenshot_analyzer.detect_visual_bugs(image_path)
    else:
        result = screenshot_analyzer.analyze_screenshot(image_path)

    return json.dumps(result, indent=2, default=str)


@mcp.tool()
def knowledge_base_stats() -> str:
    """Report how many documents each knowledge base collection currently holds."""
    # Import lazily so the store is only opened when asked for
    from core.vector_store import vector_store

    # Collect the document count for every configured collection
    stats = {
        name: vector_store.get_collection_stats(collection)["count"]
        for name, collection in vector_store.collection_names.items()
    }
    # Include the models in use so the client knows what is answering
    stats["text_model"] = settings.bedrock_text_model_id
    stats["embedding_model"] = settings.bedrock_embed_model_id
    stats["aws_region"] = settings.aws_region

    return json.dumps(stats, indent=2)


def main():
    """Run the MCP server over stdio."""
    # Log to stderr only - stdout carries the MCP protocol itself
    logger.info("Starting QE AI Assistant MCP server on stdio")
    # Serve until the client disconnects
    mcp.run()


# Allow running the server with `python -m mcp_server.qe_server`
if __name__ == "__main__":
    main()
