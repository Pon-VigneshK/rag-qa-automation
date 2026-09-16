"""Knowledge tools - let agents search the Enterprise Knowledge Layer themselves."""
# Import typing helpers for readable signatures
from typing import Any, Dict, List, Optional
# Import the tool primitives
from orchestration.tools.base import Tool, tool_registry
# Import the knowledge layer
from knowledge.enterprise_knowledge import enterprise_knowledge
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)


def search_knowledge(
    query: str,  # What to look for
    sources: Optional[List[str]] = None,  # Which sources to search
    top_k: int = 5  # Results per source
) -> Dict[str, Any]:
    """
    Search the enterprise knowledge sources.

    Args:
        query: Search query
        sources: Source keys to search (defaults to every source)
        top_k: Results per source

    Returns:
        Dictionary with the matching excerpts and where they came from
    """
    # Unknown source keys would raise - filter them out and tell the model
    known = set(enterprise_knowledge.sources)
    requested = [source for source in (sources or []) if source in known]
    ignored = [source for source in (sources or []) if source not in known]

    # Run the search
    hits = enterprise_knowledge.search(query, requested or None, top_k)

    # Render each hit compactly so several fit in the model's context
    return {
        "query": query,
        "sources_searched": requested or sorted(known),
        "ignored_sources": ignored,
        "result_count": len(hits),
        "results": [
            {
                "source": hit["source"],
                "origin": hit["metadata"].get("file_path") or hit["metadata"].get("file_name", ""),
                "similarity": round(hit["similarity"], 3),
                "excerpt": hit["document"][:2000],
            }
            for hit in hits
        ],
    }


def list_knowledge_sources() -> Dict[str, Any]:
    """
    List the knowledge sources and how much they hold.

    Returns:
        Dictionary describing each source
    """
    # The stats call also tells the model which sources are empty and not worth a search
    return {
        "sources": [
            {
                "key": row["key"],
                "purpose": row["purpose"],
                "documents": row["count"],
            }
            for row in enterprise_knowledge.stats()
        ]
    }


# Register the knowledge tools
tool_registry.register_all([
    Tool(
        name="search_knowledge",
        description=(
            "Search the enterprise knowledge base - test cases, product docs, API specs, "
            "FHIR docs, Jira history, release notes, architecture docs, historical bugs, "
            "existing Playwright tests and the source code index. Use this before "
            "designing tests or writing code so your work matches what already exists."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look for"},
                "sources": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Source keys to search. Omit to search everything. Known keys: "
                        + ", ".join(sorted(enterprise_knowledge.sources))
                    ),
                },
                "top_k": {"type": "integer", "description": "Results per source"},
            },
            "required": ["query"],
        },
        handler=search_knowledge,
        layer="Enterprise Knowledge",
    ),
    Tool(
        name="list_knowledge_sources",
        description=(
            "List the knowledge sources and how many documents each holds. Call this "
            "when you want to know what knowledge is available before searching."
        ),
        input_schema={"type": "object", "properties": {}},
        handler=list_knowledge_sources,
        layer="Enterprise Knowledge",
    ),
])
