"""Local smoke test for the Claude migration.

Runs in two stages:
  Stage 1 (no API key needed): embeddings, vector store, ingestion, retrieval
  Stage 2 (needs ANTHROPIC_API_KEY in .env): Claude text, vision, and full RAG query

Usage:
    python test_local.py
"""
import sys
import traceback
from pathlib import Path

# Ensure project root is importable
sys.path.insert(0, str(Path(__file__).parent))

PASS = "[PASS]"
FAIL = "[FAIL]"
SKIP = "[SKIP]"

results = []


def run(name, fn):
    """Run a test step and record the result."""
    try:
        detail = fn()
        results.append((PASS, name, detail or ""))
        print(f"{PASS} {name}" + (f" — {detail}" if detail else ""))
        return True
    except Exception as e:
        results.append((FAIL, name, str(e)))
        print(f"{FAIL} {name} — {e}")
        traceback.print_exc()
        return False


# ---------- Stage 1: local components (no API key required) ----------

def test_settings():
    from config.settings import settings
    assert settings.claude_model, "claude_model not set"
    assert settings.embed_model, "embed_model not set"
    return f"model={settings.claude_model}, embed={settings.embed_model}"


def test_embeddings():
    from core.embeddings import get_embeddings
    emb = get_embeddings()
    vec = emb.embed_query("patient registration test case")
    assert isinstance(vec, list) and len(vec) == emb.dimension
    assert any(v != 0.0 for v in vec), "embedding is all zeros (model failed silently)"
    docs = emb.embed_documents(["login page", "appointment booking"])
    assert len(docs) == 2 and len(docs[0]) == emb.dimension
    return f"dimension={emb.dimension}"


def test_vector_store_roundtrip():
    from core.vector_store import vector_store
    ok = vector_store.add_documents(
        collection_name="smoke_test",
        documents=["Verify login with valid credentials succeeds",
                   "Verify patient search returns matching records"],
        metadatas=[{"kind": "test"}, {"kind": "test"}],
        ids=["smoke_1", "smoke_2"],
    )
    assert ok, "add_documents returned False"
    res = vector_store.query("smoke_test", "how do I test login?", n_results=1)
    docs = res["documents"][0]
    assert docs and "login" in docs[0].lower(), f"unexpected retrieval result: {docs}"
    vector_store.delete_collection("smoke_test")
    return "ingest + similarity search + cleanup OK"


def test_ingestion():
    from training.ingest_testcases import ingest_test_cases
    from training.ingest_jira import ingest_jira_tickets
    tc = ingest_test_cases()
    jr = ingest_jira_tickets()
    assert tc["success"], f"test case ingestion failed: {tc}"
    assert jr["success"], f"jira ingestion failed: {jr}"
    return f"{tc['count']} test cases, {jr['count']} jira tickets"


def test_retrieval():
    from core.rag_pipeline import rag_pipeline
    ctx = rag_pipeline.retrieve_context("patient registration mandatory fields")
    assert "sources" in ctx
    return f"{len(ctx['sources'])} sources retrieved"


# ---------- Stage 2: Claude API (requires a real ANTHROPIC_API_KEY) ----------

def api_key_present():
    from config.settings import settings
    key = settings.anthropic_api_key or ""
    return key.startswith("sk-ant-")


def test_claude_api():
    from core.claude_client import claude_client
    status = claude_client.check_models()
    assert status["text"], "Claude API not reachable"
    return f"model {claude_client.text_model} reachable"


def test_generate_text():
    from core.claude_client import claude_client
    out = claude_client.generate_text(
        prompt="Write one positive test case title for a login page. One line only.",
        system_prompt="You are a QA engineer.",
        max_tokens=2048,
    )
    assert out and len(out.strip()) > 0
    return f"response: {out.strip()[:80]}"


def test_vision():
    from core.claude_client import claude_client
    shots = list(Path("data/screenshots").glob("*.png"))
    if not shots:
        raise AssertionError("no screenshots in data/screenshots to test vision with")
    out = claude_client.analyze_image(
        image_path=str(shots[0]),
        prompt="In one sentence, what does this screenshot show?",
        max_tokens=2048,
    )
    assert out and len(out.strip()) > 0
    return f"{shots[0].name}: {out.strip()[:80]}"


def test_full_rag_query():
    from core.rag_pipeline import rag_pipeline
    result = rag_pipeline.query("How should I test patient registration?")
    assert result.get("answer"), "empty answer"
    return f"answer ({len(result['answer'])} chars), {len(result.get('sources', []))} sources"


if __name__ == "__main__":
    print("=" * 70)
    print(" STAGE 1: Local components (no API key required)")
    print("=" * 70)
    run("Settings load", test_settings)
    run("Local embeddings (sentence-transformers)", test_embeddings)
    run("ChromaDB round-trip", test_vector_store_roundtrip)
    run("Sample data ingestion", test_ingestion)
    run("RAG retrieval", test_retrieval)

    print()
    print("=" * 70)
    print(" STAGE 2: Claude API (requires ANTHROPIC_API_KEY)")
    print("=" * 70)
    if api_key_present():
        run("Claude API reachable", test_claude_api)
        run("Text generation", test_generate_text)
        run("Vision (screenshot analysis)", test_vision)
        run("Full RAG query (retrieve + generate)", test_full_rag_query)
    else:
        print(f"{SKIP} No real API key found in .env (still the placeholder).")
        print("       Set ANTHROPIC_API_KEY=sk-ant-... in .env and rerun this script.")

    print()
    failed = [r for r in results if r[0] == FAIL]
    print(f"Result: {len(results) - len(failed)}/{len(results)} passed")
    sys.exit(1 if failed else 0)
