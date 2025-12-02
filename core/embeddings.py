"""Embeddings wrapper for nomic-embed-text via Ollama."""
# Import List type for type hints
from typing import List
# Import the base Embeddings class from LangChain
from langchain.embeddings.base import Embeddings
# Import the Ollama client from our core module
from core.ollama_client import ollama_client
# Import logger utility
from utils.logger import get_logger

# Get a logger instance for this module
logger = get_logger(__name__)


# Define a custom Embeddings class that is compatible with LangChain
class OllamaEmbeddings(Embeddings):
    """LangChain-compatible embeddings using Ollama's nomic-embed-text."""
    
    # Initialize the embeddings class
    def __init__(self):
        """Initialize Ollama embeddings."""
        # Store reference to the ollama client
        self.client = ollama_client
        # Log successful initialization
        logger.info("Initialized OllamaEmbeddings with nomic-embed-text")
    
    # Method to embed multiple documents at once
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        Embed a list of documents.
        
        Args:
            texts: List of text documents
            
        Returns:
            List of embedding vectors
        """
        # Initialize empty list to store embeddings
        embeddings = []
        # Iterate through each text document
        for text in texts:
            # Try to embed the text
            try:
                # Get embedding from ollama client
                embedding = self.client.get_embeddings(text)
                # Add embedding to list
                embeddings.append(embedding)
            # Handle any errors during embedding
            except Exception as e:
                # Log the error
                logger.error(f"Error embedding document: {e}")
                # Return zero vector on error (768 is the dimension of nomic-embed-text)
                embeddings.append([0.0] * 768)  # nomic-embed-text dimension
        
        # Return all embeddings
        return embeddings
    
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
            # Get embedding from ollama client
            return self.client.get_embeddings(text)
        # Handle any errors during embedding
        except Exception as e:
            # Log the error
            logger.error(f"Error embedding query: {e}")
            # Return zero vector on error
            return [0.0] * 768


# Factory function to get embeddings instance
def get_embeddings() -> OllamaEmbeddings:
    """Get embeddings instance."""
    # Create and return new OllamaEmbeddings instance
    return OllamaEmbeddings()
