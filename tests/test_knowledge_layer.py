"""Tests for the Enterprise Knowledge Layer's ingestion and chunking."""
# Import json to build structured source files
import json
# Import pytest for assertions and fixtures
import pytest
# Import the chunking helpers under test
from utils.text_utils import chunk_text, summarise
# Import the knowledge layer
from knowledge.enterprise_knowledge import KNOWLEDGE_SOURCES, EnterpriseKnowledge


def test_every_architecture_source_exists():
    """All ten knowledge sources from the architecture are configured."""
    for key in (
        "test_cases", "product_docs", "api_specs", "fhir_docs", "jira_history",
        "release_notes", "architecture_docs", "historical_bugs", "playwright_tests",
        "source_code_index",
    ):
        assert key in KNOWLEDGE_SOURCES, f"{key} is missing"
        assert KNOWLEDGE_SOURCES[key].purpose, f"{key} has no purpose to show the planner"


def test_an_unknown_source_names_the_valid_ones():
    """A typo in a source key should be easy to fix."""
    knowledge = EnterpriseKnowledge()

    with pytest.raises(KeyError, match="Known sources"):
        knowledge.get_source("api_spec")  # missing the plural


def test_sources_sharing_a_collection_are_searched_once():
    """Two source keys can map onto the same collection."""
    knowledge = EnterpriseKnowledge()

    collections = knowledge.collections_for(["test_cases", "test_cases", "api_specs"])

    assert len(collections) == len(set(collections))


def test_short_documents_are_not_chunked():
    """A document that already fits stays whole."""
    assert chunk_text("a short note", chunk_size=100) == ["a short note"]


def test_long_documents_are_chunked_with_overlap():
    """Chunks overlap so context is not lost at the boundary."""
    text = "\n\n".join(f"Paragraph {index}. " + "word " * 40 for index in range(20))

    chunks = chunk_text(text, chunk_size=500, overlap=100)

    assert len(chunks) > 1
    assert all(chunk.strip() for chunk in chunks)
    # Every chunk stays near the requested size
    assert all(len(chunk) <= 700 for chunk in chunks)


def test_chunking_prefers_paragraph_boundaries():
    """Chunks should not stop mid-sentence when a boundary is available."""
    text = "First part. " * 30 + "\n\n" + "Second part. " * 30

    chunks = chunk_text(text, chunk_size=400, overlap=50)

    assert len(chunks) > 1
    # No chunk should end in the middle of a word
    assert all(not chunk.endswith(("Firs", "Secon")) for chunk in chunks)


def test_empty_text_produces_no_chunks():
    """Blank files must not create empty embeddings."""
    assert chunk_text("") == []
    assert chunk_text("   \n  ") == []


def test_summarise_collapses_and_truncates():
    """Previews stay on one line and within the limit."""
    assert summarise("a\nb\nc") == "a b c"
    assert len(summarise("x" * 500, limit=50)) == 50


def test_json_sources_are_rendered_one_record_per_block(tmp_path):
    """A list of tickets becomes labelled blocks rather than one JSON blob."""
    path = tmp_path / "tickets.json"
    path.write_text(json.dumps([
        {"key": "EHR-1", "summary": "Patient search fails"},
        {"key": "EHR-2", "summary": "MRN validation missing"},
    ]))

    rendered = EnterpriseKnowledge._render_json(path.read_text(), path)

    assert "### tickets [0]" in rendered
    assert "### tickets [1]" in rendered
    assert "EHR-2" in rendered


def test_invalid_json_is_indexed_as_raw_text(tmp_path):
    """A malformed file is still worth indexing rather than dropping."""
    path = tmp_path / "broken.json"
    text = "{not valid json"

    assert EnterpriseKnowledge._render_json(text, path) == text


def test_a_missing_directory_is_reported_not_raised(tmp_path):
    """Optional sources are frequently absent; that must not break ingestion."""
    knowledge = EnterpriseKnowledge()

    result = knowledge.ingest_directory("product_docs", str(tmp_path / "nope"))

    assert result["error"] == "directory not found"
    assert result["files"] == 0
