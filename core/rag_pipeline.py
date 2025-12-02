"""RAG (Retrieval Augmented Generation) pipeline orchestration."""
# Import typing for type hints
from typing import List, Dict, Any, Optional
# Import vector store for document retrieval
from core.vector_store import vector_store
# Import ollama client for text generation
from core.ollama_client import ollama_client
# Import settings configuration
from config.settings import settings
# Import logger utility
from utils.logger import get_logger

# Get logger instance for this module
logger = get_logger(__name__)


# Define RAGPipeline class for orchestrating retrieval and generation
class RAGPipeline:
    """RAG orchestration for context-aware question answering."""
    
    def __init__(self):
        """Initialize RAG pipeline."""
        self.vector_store = vector_store
        self.ollama = ollama_client
        self.top_k = settings.top_k_results
        self.similarity_threshold = settings.similarity_threshold
        
        logger.info("Initialized RAG Pipeline")
    
    def retrieve_context(
        self,
        query: str,
        collections: Optional[List[str]] = None,
        n_results: int = None
    ) -> Dict[str, Any]:
        """
        Retrieve relevant context from vector store.
        
        Args:
            query: User query
            collections: Collections to search (defaults to all)
            n_results: Number of results per collection
            
        Returns:
            Retrieved context with sources
        """
        if collections is None:
            collections = list(self.vector_store.collection_names.values())
        
        if n_results is None:
            n_results = self.top_k
        
        logger.debug(f"Retrieving context for query: {query[:100]}...")
        
        # Query multiple collections
        results = self.vector_store.query_multiple_collections(
            query_text=query,
            collections=collections,
            n_results_per_collection=n_results
        )
        
        # Format context
        context = self._format_context(results)
        
        return context
    
    def _format_context(self, results: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        """
        Format retrieval results into structured context.
        
        Args:
            results: Raw results from vector store
            
        Returns:
            Formatted context dictionary
        """
        formatted = {
            "sources": [],
            "context_text": "",
            "by_collection": {}
        }
        
        for collection_name, collection_results in results.items():
            documents = collection_results.get("documents", [[]])[0]
            metadatas = collection_results.get("metadatas", [[]])[0]
            distances = collection_results.get("distances", [[]])[0]
            
            collection_context = []
            
            for doc, metadata, distance in zip(documents, metadatas, distances):
                # Filter by similarity threshold (lower distance = higher similarity)
                if distance > (2 - self.similarity_threshold * 2):
                    continue
                
                source = {
                    "collection": collection_name,
                    "document": doc,
                    "metadata": metadata,
                    "similarity": 1 - (distance / 2),  # Convert distance to similarity
                    "distance": distance
                }
                
                formatted["sources"].append(source)
                collection_context.append(doc)
            
            if collection_context:
                formatted["by_collection"][collection_name] = collection_context
                formatted["context_text"] += f"\n\n### From {collection_name}:\n"
                formatted["context_text"] += "\n\n".join(collection_context)
        
        return formatted
    
    def generate_response(
        self,
        query: str,
        context: Dict[str, Any],
        system_prompt: Optional[str] = None
    ) -> str:
        """
        Generate response using retrieved context.
        
        Args:
            query: User query
            context: Retrieved context
            system_prompt: Optional system prompt
            
        Returns:
            Generated response
        """
        # Build prompt with context
        context_text = context.get("context_text", "")
        
        if not context_text:
            context_text = "No relevant context found in the knowledge base."
        
        prompt = f"""Based on the following context, answer the user's question.

Context:
{context_text}

User Question: {query}

Provide a detailed and accurate answer based on the context. If the context doesn't contain enough information, acknowledge this and provide a general answer based on your knowledge."""
        
        if system_prompt is None:
            system_prompt = "You are a helpful QA engineering assistant with expertise in software testing, test case creation, and bug analysis. Provide clear, actionable responses."
        
        # Generate response
        response = self.ollama.generate_text(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=settings.max_tokens,
            temperature=settings.temperature
        )
        
        return response
    
    def query(
        self,
        query: str,
        collections: Optional[List[str]] = None,
        include_sources: bool = True
    ) -> Dict[str, Any]:
        """
        Full RAG query: retrieve context and generate response.
        
        Args:
            query: User query
            collections: Collections to search
            include_sources: Whether to include source documents
            
        Returns:
            Response with answer and optional sources
        """
        logger.info(f"RAG query: {query[:100]}...")
        
        # Retrieve context
        context = self.retrieve_context(query, collections)
        
        # Generate response
        answer = self.generate_response(query, context)
        
        result = {
            "query": query,
            "answer": answer
        }
        
        if include_sources:
            result["sources"] = context["sources"]
            result["collections_used"] = list(context["by_collection"].keys())
        
        return result
    
    def chat(
        self,
        messages: List[Dict[str, str]],
        use_rag: bool = True,
        collections: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Multi-turn chat with optional RAG enhancement.
        
        Args:
            messages: Chat history (list of {"role": "user/assistant", "content": "..."})
            use_rag: Whether to use RAG for context
            collections: Collections to search if using RAG
            
        Returns:
            Response with answer and sources
        """
        # Get last user message
        user_message = None
        for msg in reversed(messages):
            if msg["role"] == "user":
                user_message = msg["content"]
                break
        
        if not user_message:
            return {"error": "No user message found"}
        
        if use_rag:
            # RAG-enhanced response
            return self.query(user_message, collections)
        else:
            # Direct LLM response
            answer = self.ollama.chat(messages)
            return {
                "query": user_message,
                "answer": answer,
                "sources": [],
                "collections_used": []
            }


# Global RAG pipeline instance
rag_pipeline = RAGPipeline()
