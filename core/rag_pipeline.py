"""RAG (Retrieval Augmented Generation) pipeline orchestration.

Retrieve, then generate. The vector store finds documents that resemble the question;
this module decides which of them are close enough to be worth showing the model,
formats them as labelled context, and asks for an answer grounded in that context.

With MCP enabled, query(use_tools=True) adds a third step: the model may also call
live tools while answering, so a question the documents cannot answer ("how many
patients have no recorded gender?") can still be answered from the running system.
"""
# Import typing for type hints
from typing import List, Dict, Any, Optional
# Import vector store for document retrieval
from core.vector_store import vector_store
# Import the Bedrock client for text generation
from core.bedrock_client import bedrock_client
# Import the MCP tool agent so answers can draw on live systems
from core.agent import tool_agent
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
        # Where the documents and their embeddings live
        self.vector_store = vector_store
        # Who generates the answer
        self.llm = bedrock_client
        # How many documents to pull from each collection
        self.top_k = settings.top_k_results
        # How close a match must be before it is shown to the model at all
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
                # ChromaDB reports cosine DISTANCE on a 0..2 scale, where 0 means
                # identical. The configured threshold is a SIMILARITY, so it is
                # converted here: similarity s corresponds to distance 2 - 2s.
                # Weak matches are dropped rather than passed on - an irrelevant
                # document in the context does more harm than no document at all,
                # because the model will try to make use of whatever it is given.
                if distance > (2 - self.similarity_threshold * 2):
                    continue
                
                source = {
                    "collection": collection_name,
                    "document": doc,
                    "metadata": metadata,
                    # The inverse of the conversion above, so callers and the UI can
                    # show a similarity percentage rather than a raw distance
                    "similarity": 1 - (distance / 2),
                    "distance": distance
                }
                
                formatted["sources"].append(source)
                collection_context.append(doc)
            
            # Label each block with the collection it came from. The model uses the
            # labels to attribute its answer, and a reader uses them to check it.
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
        
        # Say plainly that nothing was found. Left blank, the model fills the silence
        # with plausible-sounding project detail it has no basis for.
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
        response = self.llm.generate_text(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=settings.max_tokens,
            temperature=settings.temperature
        )
        
        return response
    
    def generate_response_with_tools(
        self,
        query: str,
        context: Dict[str, Any],
        system_prompt: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate a response that may call MCP tools alongside the retrieved context.

        The knowledge base answers "what did we write down about this"; the MCP tools
        answer "what is true in the running system right now". Giving the model both
        lets it ground an answer in live data instead of stale documents.

        Args:
            query: User query
            context: Retrieved context
            system_prompt: Optional system prompt

        Returns:
            Dictionary with the answer and the tool calls that were made
        """
        # Fall back to the retrieved context when no tools are connected
        context_text = context.get("context_text", "") or "No relevant context found in the knowledge base."

        # Ask the model to prefer live tool data over the static knowledge base
        prompt = f"""Answer the user's question about the application under test.

Knowledge base context:
{context_text}

User Question: {query}

The knowledge base above may be incomplete or out of date. When a tool can give you
the current answer (for example by inspecting the application database), call it and
base your answer on what it returns. Say which source each part of your answer came
from."""

        # Run the tool loop and hand back both the answer and the transcript
        return tool_agent.run(prompt=prompt, system_prompt=system_prompt)

    def query(
        self,
        query: str,
        collections: Optional[List[str]] = None,
        include_sources: bool = True,
        use_tools: bool = False
    ) -> Dict[str, Any]:
        """
        Full RAG query: retrieve context and generate response.
        
        Args:
            query: User query
            collections: Collections to search
            include_sources: Whether to include source documents
            use_tools: Whether to let the model call MCP tools while answering
            
        Returns:
            Response with answer and optional sources
        """
        logger.info(f"RAG query: {query[:100]}...")
        
        # Retrieve context
        context = self.retrieve_context(query, collections)
        
        # Track the tool calls made while answering, if any
        tool_calls = []
        
        if use_tools and tool_agent.available:
            # Let the model combine the retrieved context with live MCP tools
            agent_result = self.generate_response_with_tools(query, context)
            answer = agent_result["answer"]
            tool_calls = agent_result["tool_calls"]
        else:
            # Generate response from the retrieved context alone
            answer = self.generate_response(query, context)
        
        result = {
            "query": query,
            "answer": answer,
            "tool_calls": tool_calls
        }
        
        if include_sources:
            result["sources"] = context["sources"]
            result["collections_used"] = list(context["by_collection"].keys())
        
        return result
    
    def chat(
        self,
        messages: List[Dict[str, str]],
        use_rag: bool = True,
        collections: Optional[List[str]] = None,
        use_tools: bool = False
    ) -> Dict[str, Any]:
        """
        Multi-turn chat with optional RAG enhancement.
        
        Args:
            messages: Chat history (list of {"role": "user/assistant", "content": "..."})
            use_rag: Whether to use RAG for context
            collections: Collections to search if using RAG
            use_tools: Whether to let the model call MCP tools while answering
            
        Returns:
            Response with answer and sources
        """
        # Get last user message
        # Retrieval keys off the most recent user turn - walking backwards finds it
        # whether or not the history ends with an assistant reply
        user_message = None
        for msg in reversed(messages):
            if msg["role"] == "user":
                user_message = msg["content"]
                break
        
        if not user_message:
            return {"error": "No user message found"}
        
        if use_rag:
            # RAG-enhanced response
            return self.query(user_message, collections, use_tools=use_tools)
        else:
            # Direct LLM response
            answer = self.llm.chat(messages)
            return {
                "query": user_message,
                "answer": answer,
                "sources": [],
                "collections_used": [],
                "tool_calls": []
            }


# A single shared instance used by the services, the UI and the MCP server
rag_pipeline = RAGPipeline()
