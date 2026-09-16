"""Embeddings wrapper for Amazon Bedrock embedding models."""
# Import List type hint for type annotations
from typing import List
# Import the Bedrock client singleton
from core.bedrock_client import bedrock_client
# Import settings for the configured vector dimension
from config.settings import settings
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# LangChain is optional - fall back to a minimal interface when it is absent so the
# vector store keeps working without pulling the whole LangChain dependency tree
try:
    from langchain.embeddings.base import Embeddings
except ImportError:  # pragma: no cover - exercised only when LangChain is missing
    class Embeddings:  # type: ignore[no-redef]
        """Minimal stand-in for the LangChain Embeddings interface."""


class BedrockEmbeddings(Embeddings):
    """LangChain-compatible embeddings backed by Amazon Bedrock."""

    def __init__(self):
        """Initialize Bedrock embeddings."""
        # Store a reference to the shared Bedrock client
        self.client = bedrock_client
        # Cache the vector dimension so fallback vectors match the collection
        self.dimensions = settings.bedrock_embed_dimensions
        # Log which embedding model backs this instance
        logger.info(f"Initialized BedrockEmbeddings with {self.client.embed_model}")

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        Embed a list of documents.

        Args:
            texts: List of text documents

        Returns:
            List of embedding vectors
        """
        # Collect one vector per input document
        embeddings = []
        # Bedrock embedding models take one document per request
        for text in texts:
            try:
                # Ask Bedrock for the vector
                embedding = self.client.get_embeddings(text)
                embeddings.append(embedding)
            except Exception as e:
                # Keep the batch aligned with a zero vector so indexes stay in sync
                logger.error(f"Error embedding document: {e}")
                embeddings.append([0.0] * self.dimensions)

        return embeddings

    def embed_query(self, text: str) -> List[float]:
        """
        Embed a single query.

        Args:
            text: Query text

        Returns:
            Embedding vector
        """
        try:
            # Ask Bedrock for the query vector
            return self.client.get_embeddings(text)
        except Exception as e:
            # A zero vector returns no useful matches but keeps the app responsive
            logger.error(f"Error embedding query: {e}")
            return [0.0] * self.dimensions


def get_embeddings() -> BedrockEmbeddings:
    """Get embeddings instance."""
    # Create and return a new BedrockEmbeddings instance
    return BedrockEmbeddings()
