"""Local embeddings via sentence-transformers (runs on CPU, no server required)."""
# Import List type for type hints
from typing import List, Optional
# Import settings configuration
from config.settings import settings
# Import logger utility
from utils.logger import get_logger

# Get a logger instance for this module
logger = get_logger(__name__)


# Define an embeddings class exposing embed_documents/embed_query
class SentenceTransformerEmbeddings:
    """Embeddings using a local sentence-transformers model."""

    # Initialize the embeddings class
    def __init__(self, model_name: Optional[str] = None):
        """Initialize sentence-transformers embeddings.

        Args:
            model_name: Hugging Face model name (defaults to settings.embed_model)
        """
        # Import here so the dependency is only required when embeddings are used
        from sentence_transformers import SentenceTransformer

        # Store the model name (from parameter or settings)
        self.model_name = model_name or settings.embed_model
        # Load the model (downloaded from Hugging Face on first use, then cached)
        self.model = SentenceTransformer(self.model_name)
        # Store the embedding dimension for error fallbacks
        # (method was renamed in newer sentence-transformers releases)
        if hasattr(self.model, "get_embedding_dimension"):
            self.dimension = self.model.get_embedding_dimension()
        else:
            self.dimension = self.model.get_sentence_embedding_dimension()

        # Log successful initialization
        logger.info(
            f"Initialized SentenceTransformerEmbeddings with {self.model_name} "
            f"({self.dimension} dimensions)"
        )

    # Method to embed multiple documents at once
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        Embed a list of documents.

        Args:
            texts: List of text documents

        Returns:
            List of embedding vectors
        """
        # Try to embed all documents in one batch (much faster than one-by-one)
        try:
            return self.model.encode(texts, show_progress_bar=False).tolist()
        # Handle any errors during embedding
        except Exception as e:
            # Log the error
            logger.error(f"Error embedding documents: {e}")
            # Return zero vectors on error
            return [[0.0] * self.dimension for _ in texts]

    # Method to embed a single query
    def embed_query(self, text: str) -> List[float]:
        """
        Embed a single query.

        Args:
            text: Query text

        Returns:
            Embedding vector
        """
        # Try to embed the query
        try:
            return self.model.encode(text, show_progress_bar=False).tolist()
        # Handle any errors during embedding
        except Exception as e:
            # Log the error
            logger.error(f"Error embedding query: {e}")
            # Return zero vector on error
            return [0.0] * self.dimension


# Module-level singleton (model loading is expensive, so reuse one instance)
_embeddings: Optional[SentenceTransformerEmbeddings] = None


# Factory function to get embeddings instance
def get_embeddings() -> SentenceTransformerEmbeddings:
    """Get the shared embeddings instance."""
    global _embeddings
    # Create the instance on first use
    if _embeddings is None:
        _embeddings = SentenceTransformerEmbeddings()
    # Return the shared instance
    return _embeddings
