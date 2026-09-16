"""Text processing utilities shared by the ingestion pipelines."""
# Import typing helpers for readable signatures
from typing import Iterable, List
# Import settings for the default chunk sizing
from config.settings import settings


def chunk_text(
    text: str,  # The document to split
    chunk_size: int = None,  # Characters per chunk
    overlap: int = None  # Characters repeated between adjacent chunks
) -> List[str]:
    """
    Split a long document into overlapping chunks for embedding.

    Chunks break on paragraph or sentence boundaries where one is available near
    the end of the window, so a chunk rarely stops mid-sentence.

    Args:
        text: The document to split
        chunk_size: Maximum characters per chunk (defaults to settings)
        overlap: Characters of context repeated between chunks (defaults to settings)

    Returns:
        List of chunks, or a single-item list when the text already fits
    """
    # Fall back to the configured sizing
    size = chunk_size or settings.chunk_size
    step_back = overlap if overlap is not None else settings.chunk_overlap

    # Normalise whitespace-only input away
    text = (text or "").strip()
    if not text:
        return []

    # Short documents are a single chunk
    if len(text) <= size:
        return [text]

    chunks: List[str] = []
    start = 0

    # Walk the document one window at a time
    while start < len(text):
        end = min(start + size, len(text))

        # Prefer to break on a paragraph or sentence boundary near the window end
        if end < len(text):
            window = text[start:end]
            for marker in ("\n\n", "\n", ". ", "? ", "! "):
                boundary = window.rfind(marker)
                # Only accept a boundary in the last third of the window, so chunks
                # stay close to the requested size
                if boundary > size * 2 // 3:
                    end = start + boundary + len(marker)
                    break

        # Keep the chunk when it has content
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        # The final window ends the loop
        if end >= len(text):
            break

        # Step forward, repeating `overlap` characters for continuity
        start = max(end - step_back, start + 1)

    return chunks


def summarise(text: str, limit: int = 200) -> str:
    """
    Shorten text for log lines and UI previews.

    Args:
        text: Text to shorten
        limit: Maximum characters to keep

    Returns:
        The text, truncated with an ellipsis when it was too long
    """
    # Collapse newlines so previews stay on one line
    flat = " ".join((text or "").split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def join_nonempty(parts: Iterable[str], separator: str = "\n") -> str:
    """Join the parts that actually have content."""
    # Filter out None and blank strings before joining
    return separator.join(part for part in parts if part and part.strip())
