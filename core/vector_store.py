"""ChromaDB vector store management."""
# Import chromadb library for vector database operations
import chromadb
# Import ChromaDB settings configuration
from chromadb.config import Settings as ChromaSettings
# Import typing for type hints
from typing import List, Dict, Any, Optional
# Import pathlib for path handling
from pathlib import Path
# Import application settings
from config.settings import settings
# Import embeddings function
from core.embeddings import get_embeddings
# Import logger utility
from utils.logger import get_logger

# Get logger instance for this module
logger = get_logger(__name__)


# Define VectorStore class for ChromaDB management
class VectorStore:
    """ChromaDB vector store for RAG system."""
    
    # Initialize the vector store
    def __init__(self, persist_directory: Optional[str] = None):
        """
        Initialize ChromaDB client and collections.
        
        Args:
            persist_directory: Directory to persist vector store
        """
        # Set persistence directory
        self.persist_dir = persist_directory or settings.chroma_persist_dir
        # Create directory if it doesn't exist
        Path(self.persist_dir).mkdir(parents=True, exist_ok=True)
        
        # Initialize ChromaDB client with persistence enabled
        self.client = chromadb.PersistentClient(
            path=self.persist_dir,
            settings=ChromaSettings(
                anonymized_telemetry=False,  # Disable telemetry
                allow_reset=True  # Allow reset operations
            )
        )
        
        # Initialize embeddings function
        self.embeddings = get_embeddings()
        
        # Define collection names for different data types
        self.collection_names = {
            "screenshots": settings.chroma_collection_screenshots,
            "test_cases": settings.chroma_collection_testcases,
            "jira": settings.chroma_collection_jira,
            "requirements": settings.chroma_collection_requirements
        }
        
        # Log initialization
        logger.info(f"Initialized ChromaDB at {self.persist_dir}")
    
    # Get or create a collection
    def get_or_create_collection(self, collection_name: str):
        """
        Get existing collection or create new one.
        
        Args:
            collection_name: Name of the collection
            
        Returns:
            ChromaDB collection
        """
        # Try to get or create collection
        try:
            # Get or create collection with cosine similarity metric
            collection = self.client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"}  # Use cosine similarity
            )
            # Log access
            logger.debug(f"Accessed collection: {collection_name}")
            # Return the collection
            return collection
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error accessing collection {collection_name}: {e}")
            # Re-raise exception
            raise
    
    # Add documents to a collection
    def add_documents(
        self,
        collection_name: str,  # Target collection
        documents: List[str],  # List of text documents
        metadatas: Optional[List[Dict[str, Any]]] = None,  # Optional metadata
        ids: Optional[List[str]] = None  # Optional custom IDs
    ) -> bool:
        """
        Add documents to a collection.
        
        Args:
            collection_name: Target collection name
            documents: List of text documents
            metadatas: Optional metadata for each document
            ids: Optional custom IDs (auto-generated if not provided)
            
        Returns:
            Success status
        """
        # Try to add documents
        try:
            # Get or create collection
            collection = self.get_or_create_collection(collection_name)
            
            # Generate IDs if not provided
            if ids is None:
                # Get current count of documents
                existing_count = collection.count()
                # Generate sequential IDs
                ids = [f"{collection_name}_{existing_count + i}" for i in range(len(documents))]
            
            # Generate embeddings for all documents
            embeddings = self.embeddings.embed_documents(documents)
            
            # Add to collection
            collection.add(
                documents=documents,  # Text documents
                embeddings=embeddings,  # Pre-computed embeddings
                metadatas=metadatas,  # Metadata
                ids=ids  # Document IDs
            )
            
            # Log success
            logger.info(f"Added {len(documents)} documents to {collection_name}")
            # Return success
            return True
            
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error adding documents to {collection_name}: {e}")
            # Return failure
            return False
    
    # Query a collection for similar documents
    def query(
        self,
        collection_name: str,  # Collection to query
        query_text: str,  # Query text
        n_results: int = 5,  # Number of results
        where: Optional[Dict[str, Any]] = None  # Optional metadata filter
    ) -> Dict[str, Any]:
        """
        Query a collection for similar documents.
        
        Args:
            collection_name: Collection to query
            query_text: Query text
            n_results: Number of results to return
            where: Optional metadata filter
            
        Returns:
            Query results with documents, metadatas, and distances
        """
        # Try to query collection
        try:
            # Get or create collection
            collection = self.get_or_create_collection(collection_name)
            
            # Generate embedding for query text
            query_embedding = self.embeddings.embed_query(query_text)
            
            # Perform similarity search
            results = collection.query(
                query_embeddings=[query_embedding],  # Query embedding
                n_results=n_results,  # Number of results
                where=where  # Optional filters
            )
            
            # Log query
            logger.debug(f"Queried {collection_name} with {n_results} results")
            # Return results
            return results
            
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error querying {collection_name}: {e}")
            # Return empty results on error
            return {"documents": [[]], "metadatas": [[]], "distances": [[]]}
    
    # Query multiple collections
    def query_multiple_collections(
        self,
        query_text: str,  # Query text
        collections: List[str],  # Collections to search
        n_results_per_collection: int = 3  # Results per collection
    ) -> Dict[str, Dict[str, Any]]:
        """
        Query multiple collections and combine results.
        
        Args:
            query_text: Query text
            collections: List of collection names
            n_results_per_collection: Results per collection
            
        Returns:
            Dictionary mapping collection names to results
        """
        # Initialize results dictionary
        results = {}
        
        # Query each collection
        for collection_name in collections:
            # Query this collection
            results[collection_name] = self.query(
                collection_name=collection_name,
                query_text=query_text,
                n_results=n_results_per_collection
            )
        
        # Return all results
        return results
    
    # Get statistics about a collection
    def get_collection_stats(self, collection_name: str) -> Dict[str, Any]:
        """
        Get statistics about a collection.
        
        Args:
            collection_name: Collection name
            
        Returns:
            Statistics dictionary
        """
        # Try to get statistics
        try:
            # Get or create collection
            collection = self.get_or_create_collection(collection_name)
            # Get count of documents
            count = collection.count()
            
            # Return statistics
            return {
                "name": collection_name,
                "count": count,
                "exists": True
            }
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error getting stats for {collection_name}: {e}")
            # Return empty stats
            return {
                "name": collection_name,
                "count": 0,
                "exists": False
            }
    
    # Delete a collection
    def delete_collection(self, collection_name: str) -> bool:
        """
        Delete a collection.
        
        Args:
            collection_name: Collection to delete
            
        Returns:
            Success status
        """
        # Try to delete collection
        try:
            # Delete the collection
            self.client.delete_collection(name=collection_name)
            # Log deletion
            logger.info(f"Deleted collection: {collection_name}")
            # Return success
            return True
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error deleting collection {collection_name}: {e}")
            # Return failure
            return False
    
    # Reset all collections
    def reset_all(self) -> bool:
        """
        Reset all collections (use with caution).
        
        Returns:
            Success status
        """
        # Try to reset
        try:
            # Reset all collections
            self.client.reset()
            # Log warning about reset
            logger.warning("Reset all ChromaDB collections")
            # Return success
            return True
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error resetting ChromaDB: {e}")
            # Return failure
            return False


# Create global singleton instance of VectorStore
vector_store = VectorStore()
