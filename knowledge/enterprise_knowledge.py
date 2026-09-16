"""Enterprise Knowledge Layer - the sources the QE agents reason over.

Each source is a ChromaDB collection with its own ingestion rules. Agents ask this
layer for context rather than talking to the vector store directly, so a single
place decides which sources answer which kind of question.
"""
# Import json to read structured source files
import json
# Import typing helpers for readable signatures
from typing import Any, Dict, Iterable, List, Optional
# Import dataclass for the source descriptors
from dataclasses import dataclass, field
# Import Path for filesystem ingestion
from pathlib import Path
# Import settings for collection names and retrieval tuning
from config.settings import settings
# Import the vector store singleton
from core.vector_store import vector_store
# Import chunking helpers
from utils.text_utils import chunk_text, summarise
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)


@dataclass(frozen=True)
class KnowledgeSource:
    """One source of enterprise knowledge backed by a vector store collection."""

    # Stable key used in configuration and agent definitions
    key: str
    # Human readable name shown in the UI
    label: str
    # What this source is good for - shown to the planner when it picks sources
    purpose: str
    # Backing ChromaDB collection
    collection: str
    # Default directory documents are ingested from
    default_dir: str
    # File extensions ingested from that directory
    extensions: tuple = (".md", ".txt", ".json")
    # Whether the source holds code rather than prose
    is_code: bool = False


# The ten sources from the QE architecture, plus the screenshot collection the
# vision services already populate
KNOWLEDGE_SOURCES: Dict[str, KnowledgeSource] = {
    source.key: source
    for source in [
        KnowledgeSource(
            key="test_cases",
            label="Test Cases",
            purpose="Existing manual and automated test cases, with steps and expected results",
            collection=settings.chroma_collection_testcases,
            default_dir="data/test_cases",
        ),
        KnowledgeSource(
            key="product_docs",
            label="Product Documentation",
            purpose="Feature specifications, user guides and business rules",
            collection="product_docs",
            default_dir="data/knowledge/product_docs",
        ),
        KnowledgeSource(
            key="api_specs",
            label="API Specifications",
            purpose="REST/GraphQL contracts, endpoints, payloads and status codes",
            collection="api_specs",
            default_dir="data/knowledge/api_specs",
            extensions=(".md", ".txt", ".json", ".yaml", ".yml"),
        ),
        KnowledgeSource(
            key="fhir_docs",
            label="FHIR Documentation",
            purpose="FHIR resource definitions, profiles and healthcare interoperability rules",
            collection="fhir_docs",
            default_dir="data/knowledge/fhir_docs",
            extensions=(".md", ".txt", ".json"),
        ),
        KnowledgeSource(
            key="jira_history",
            label="Jira History",
            purpose="Past stories, defects and their resolutions",
            collection=settings.chroma_collection_jira,
            default_dir="data/jira_tickets",
        ),
        KnowledgeSource(
            key="release_notes",
            label="Release Notes",
            purpose="What changed in each release and which areas it touched",
            collection="release_notes",
            default_dir="data/knowledge/release_notes",
        ),
        KnowledgeSource(
            key="architecture_docs",
            label="Architecture Docs",
            purpose="System design, service boundaries, data flows and integrations",
            collection="architecture_docs",
            default_dir="data/knowledge/architecture_docs",
        ),
        KnowledgeSource(
            key="historical_bugs",
            label="Historical Bugs",
            purpose="Defect patterns, root causes and the regressions they caused",
            collection="historical_bugs",
            default_dir="data/knowledge/historical_bugs",
        ),
        KnowledgeSource(
            key="playwright_tests",
            label="Playwright Tests",
            purpose="Existing end-to-end tests, page objects, selectors and fixtures",
            collection="playwright_tests",
            default_dir="tests/e2e",
            extensions=(".ts", ".js", ".py", ".spec.ts", ".spec.js"),
            is_code=True,
        ),
        KnowledgeSource(
            key="source_code_index",
            label="Source Code Index",
            purpose="Application source: components, routes, validation rules and helpers",
            collection="source_code_index",
            default_dir="src",
            extensions=(".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".go", ".rb"),
            is_code=True,
        ),
        KnowledgeSource(
            key="screenshots",
            label="Screenshots",
            purpose="Vision analyses of application screens, their elements and workflows",
            collection=settings.chroma_collection_screenshots,
            default_dir="data/screenshots",
        ),
        KnowledgeSource(
            key="requirements",
            label="Requirements",
            purpose="Acceptance criteria and requirement statements",
            collection=settings.chroma_collection_requirements,
            default_dir="data/knowledge/requirements",
        ),
    ]
}

# Directories and files never walked when indexing code
CODE_SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", "venv", ".venv", "dist", "build",
    ".next", "target", "coverage", ".pytest_cache", ".mypy_cache",
}

# Skip files larger than this when indexing code - they are usually generated
MAX_CODE_FILE_BYTES = 400_000


class EnterpriseKnowledge:
    """Ingests into and retrieves from the enterprise knowledge sources."""

    def __init__(self):
        """Initialize against the shared vector store."""
        # The knowledge layer is a façade over the vector store
        self.store = vector_store
        # Expose the source catalogue for callers and the UI
        self.sources = KNOWLEDGE_SOURCES
        logger.info(f"Enterprise knowledge layer ready with {len(self.sources)} sources")

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def get_source(self, key: str) -> KnowledgeSource:
        """
        Resolve a source key, raising a helpful error for typos.

        Args:
            key: Source key such as "api_specs"

        Returns:
            The matching KnowledgeSource
        """
        # An unknown key is a configuration error worth naming explicitly
        if key not in self.sources:
            raise KeyError(
                f"Unknown knowledge source '{key}'. "
                f"Known sources: {', '.join(sorted(self.sources))}"
            )
        return self.sources[key]

    def collections_for(self, keys: Optional[Iterable[str]] = None) -> List[str]:
        """
        Map source keys to their backing collection names.

        Args:
            keys: Source keys, or None for every source

        Returns:
            List of collection names, de-duplicated and order preserving
        """
        # Default to every configured source
        selected = list(keys) if keys is not None else list(self.sources)

        collections: List[str] = []
        for key in selected:
            collection = self.get_source(key).collection
            # Two sources may share a collection - only search it once
            if collection not in collections:
                collections.append(collection)
        return collections

    # ------------------------------------------------------------------
    # Ingestion
    # ------------------------------------------------------------------
    def ingest_documents(
        self,
        source_key: str,  # Which knowledge source to load into
        documents: List[str],  # Raw document texts
        metadatas: Optional[List[Dict[str, Any]]] = None,  # Per-document metadata
        chunk: bool = True  # Whether to split long documents
    ) -> int:
        """
        Add documents to a knowledge source.

        Args:
            source_key: Target source key
            documents: Document texts
            metadatas: Optional metadata per document
            chunk: Whether to split documents that exceed the chunk size

        Returns:
            Number of chunks written
        """
        # Resolve the target collection
        source = self.get_source(source_key)
        # Default the metadata to one empty dict per document
        metadatas = metadatas or [{} for _ in documents]

        # Expand each document into the chunks that will be embedded
        chunk_texts: List[str] = []
        chunk_metas: List[Dict[str, Any]] = []

        for document, metadata in zip(documents, metadatas):
            pieces = chunk_text(document) if chunk else [document]
            for index, piece in enumerate(pieces):
                chunk_texts.append(piece)
                # Carry the source and chunk position so results can be traced back
                chunk_metas.append({
                    **metadata,
                    "knowledge_source": source.key,
                    "chunk_index": index,
                    "chunk_count": len(pieces),
                })

        # Nothing to do for an empty batch
        if not chunk_texts:
            logger.warning(f"No content to ingest into {source.key}")
            return 0

        # Hand the batch to the vector store, which embeds and persists it
        self.store.add_documents(
            collection_name=source.collection,
            documents=chunk_texts,
            metadatas=chunk_metas,
        )
        logger.info(f"Ingested {len(chunk_texts)} chunk(s) into {source.label}")
        return len(chunk_texts)

    def ingest_directory(
        self,
        source_key: str,  # Which knowledge source to load into
        directory: Optional[str] = None,  # Directory to walk (defaults to the source's)
        recursive: bool = True  # Whether to descend into subdirectories
    ) -> Dict[str, Any]:
        """
        Ingest every matching file in a directory into a knowledge source.

        Args:
            source_key: Target source key
            directory: Directory to walk, defaulting to the source's default_dir
            recursive: Whether to walk subdirectories

        Returns:
            Summary with the file and chunk counts
        """
        # Resolve the source and the directory to walk
        source = self.get_source(source_key)
        root = Path(directory or source.default_dir)

        # A missing directory is normal for optional sources - report it, don't raise
        if not root.exists():
            logger.warning(f"{source.label}: directory {root} does not exist")
            return {"source": source.key, "directory": str(root), "files": 0, "chunks": 0,
                    "skipped": [], "error": "directory not found"}

        # Collect the files to read
        pattern = "**/*" if recursive else "*"
        documents: List[str] = []
        metadatas: List[Dict[str, Any]] = []
        skipped: List[str] = []

        for path in sorted(root.glob(pattern)):
            # Only read files with a matching extension
            if not path.is_file() or not path.name.endswith(source.extensions):
                continue
            # Never walk dependency or build directories when indexing code
            if any(part in CODE_SKIP_DIRS for part in path.parts):
                continue
            # Skip very large generated files
            if source.is_code and path.stat().st_size > MAX_CODE_FILE_BYTES:
                skipped.append(f"{path} (too large)")
                continue

            try:
                # Read the file, ignoring bytes that are not valid text
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as e:
                skipped.append(f"{path} ({e})")
                continue

            # JSON files are rendered so the model sees readable key/value text
            if path.suffix == ".json":
                text = self._render_json(text, path)

            # Skip empty files
            if not text.strip():
                continue

            documents.append(text)
            metadatas.append({
                "file_path": str(path),
                "file_name": path.name,
                "source_label": source.label,
            })

        # Write everything in one batch
        chunks = self.ingest_documents(source.key, documents, metadatas) if documents else 0

        return {
            "source": source.key,
            "directory": str(root),
            "files": len(documents),
            "chunks": chunks,
            "skipped": skipped,
        }

    @staticmethod
    def _render_json(text: str, path: Path) -> str:
        """Render a JSON file as readable text, one record per block."""
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            # Not valid JSON - index the raw text rather than dropping the file
            return text

        # A list of records becomes one labelled block per record
        if isinstance(data, list):
            blocks = []
            for index, record in enumerate(data):
                body = json.dumps(record, indent=2, default=str)
                blocks.append(f"### {path.stem} [{index}]\n{body}")
            return "\n\n".join(blocks)

        # A single object is rendered whole
        return f"### {path.stem}\n{json.dumps(data, indent=2, default=str)}"

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------
    def search(
        self,
        query: str,  # What to look for
        sources: Optional[List[str]] = None,  # Source keys to search
        top_k: Optional[int] = None  # Results per source
    ) -> List[Dict[str, Any]]:
        """
        Search one or more knowledge sources.

        Args:
            query: Search query
            sources: Source keys to search (defaults to every source)
            top_k: Results per source

        Returns:
            List of hits sorted by similarity, each carrying its source and metadata
        """
        # Resolve which collections to hit
        collections = self.collections_for(sources)
        limit = top_k or settings.top_k_results

        # Query every collection in turn
        raw = self.store.query_multiple_collections(
            query_text=query,
            collections=collections,
            n_results_per_collection=limit,
        )

        # Flatten the per-collection results into one ranked list
        hits: List[Dict[str, Any]] = []
        for collection, results in raw.items():
            documents = results.get("documents", [[]])[0]
            metadatas = results.get("metadatas", [[]])[0]
            distances = results.get("distances", [[]])[0]

            for document, metadata, distance in zip(documents, metadatas, distances):
                # ChromaDB cosine distance runs 0..2, so similarity is 1 - d/2
                similarity = 1 - (distance / 2)
                # Drop weak matches so agents are not fed noise
                if similarity < settings.similarity_threshold:
                    continue
                hits.append({
                    "collection": collection,
                    "source": (metadata or {}).get("knowledge_source", collection),
                    "document": document,
                    "metadata": metadata or {},
                    "similarity": similarity,
                })

        # Strongest matches first
        hits.sort(key=lambda hit: hit["similarity"], reverse=True)
        return hits

    def build_context(
        self,
        query: str,  # What the agent needs context for
        sources: Optional[List[str]] = None,  # Source keys to search
        top_k: Optional[int] = None,  # Results per source
        max_chars: int = 12000  # Hard ceiling on the rendered context
    ) -> Dict[str, Any]:
        """
        Search the knowledge layer and render the hits as prompt context.

        Args:
            query: What the agent needs context for
            sources: Source keys to search
            top_k: Results per source
            max_chars: Maximum characters of rendered context

        Returns:
            Dictionary with the rendered text, the hits behind it and the sources used
        """
        # Retrieve the raw hits
        hits = self.search(query, sources, top_k)

        # Render strongest-first until the budget runs out
        blocks: List[str] = []
        used: List[Dict[str, Any]] = []
        length = 0

        for hit in hits:
            label = self.sources[hit["source"]].label if hit["source"] in self.sources else hit["collection"]
            origin = hit["metadata"].get("file_path") or hit["metadata"].get("file_name") or ""
            header = f"### {label}" + (f" - {origin}" if origin else "")
            block = f"{header} (similarity {hit['similarity']:.0%})\n{hit['document']}"

            # Stop before exceeding the context budget
            if length + len(block) > max_chars:
                break

            blocks.append(block)
            used.append(hit)
            length += len(block)

        return {
            "query": query,
            "context_text": "\n\n".join(blocks),
            "hits": used,
            "sources_used": sorted({hit["source"] for hit in used}),
            "truncated": len(used) < len(hits),
        }

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------
    def stats(self) -> List[Dict[str, Any]]:
        """
        Report the document count for every knowledge source.

        Returns:
            One row per source with its label, collection and document count
        """
        # Collect counts per source, tolerating collections that do not exist yet
        rows = []
        for source in self.sources.values():
            stats = self.store.get_collection_stats(source.collection)
            rows.append({
                "key": source.key,
                "label": source.label,
                "collection": source.collection,
                "purpose": source.purpose,
                "count": stats["count"],
                "default_dir": source.default_dir,
            })
        return rows

    def catalogue_for_prompt(self) -> str:
        """Describe the available sources so the planner can choose between them."""
        # One line per source keeps the planner prompt compact
        return "\n".join(
            f"- {source.key}: {source.purpose}" for source in self.sources.values()
        )


# Create a global knowledge layer instance shared by the whole application
enterprise_knowledge = EnterpriseKnowledge()
