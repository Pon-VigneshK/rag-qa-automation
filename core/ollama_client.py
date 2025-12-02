"""Ollama client integration for local LLM interaction."""
# Import ollama Python client library
import ollama
# Import typing for type hints
from typing import Optional, List, Dict, Any, Generator
# Import settings configuration
from config.settings import settings
# Import logger utility
from utils.logger import get_logger
# Import base64 for encoding images
import base64
# Import Path for file path handling
from pathlib import Path

# Get logger instance for this module
logger = get_logger(__name__)


# Define OllamaClient class to wrap Ollama functionality
class OllamaClient:
    """Wrapper for Ollama Python client."""
    
    # Initialize the Ollama client with configuration
    def __init__(self, base_url: Optional[str] = None):
        """
        Initialize Ollama client.
        
        Args:
            base_url: Ollama server URL (defaults to settings)
        """
        # Set the base URL (from parameter or settings)
        self.base_url = base_url or settings.ollama_base_url
        # Set the vision model name
        self.vision_model = settings.ollama_vision_model
        # Set the text generation model name
        self.text_model = settings.ollama_text_model
        # Set the embedding model name
        self.embed_model = settings.ollama_embed_model
        
        # Log initialization
        logger.info(f"Initialized Ollama client: {self.base_url}")
        
    # Check if required models are available on the Ollama server
    def check_models(self) -> Dict[str, bool]:
        """
        Check if required models are available.
        
        Returns:
            Dictionary with model availability status
        """
        # Try to check models
        try:
            # Get list of available models
            available_models = ollama.list()
            # Extract model names from response (models have .model attribute, not ['name'])
            model_names = [model.model for model in available_models.models]
            
            # Helper function to check if a model is available (handles tags like :latest)
            def is_model_available(required_model: str) -> bool:
                """Check if model is available, comparing base names without tags."""
                for available in model_names:
                    # Check exact match first
                    if available == required_model:
                        return True
                    # Check if the available model starts with required model name
                    # This handles cases like "llama3.2-vision:latest" matching "llama3.2-vision"
                    if available.startswith(required_model + ":"):
                        return True
                return False
            
            # Return availability status for each model
            return {
                "vision": is_model_available(self.vision_model),
                "text": is_model_available(self.text_model),
                "embed": is_model_available(self.embed_model),
                "all_available": all([
                    is_model_available(self.vision_model),
                    is_model_available(self.text_model),
                    is_model_available(self.embed_model)
                ])
            }
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error checking models: {e}")
            # Return all false on error
            return {"vision": False, "text": False, "embed": False, "all_available": False}
    
    # Generate text using the text model
    def generate_text(
        self,
        prompt: str,  # The user prompt
        system_prompt: Optional[str] = None,  # Optional system context
        max_tokens: Optional[int] = None,  # Optional token limit
        temperature: Optional[float] = None,  # Optional sampling temperature
        stream: bool = False  # Whether to stream response
    ) -> str:
        """
        Generate text using llama3.1 model.
        
        Args:
            prompt: User prompt
            system_prompt: System prompt for context
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature (0.0-1.0)
            stream: Whether to stream the response
            
        Returns:
            Generated text
        """
        # Try to generate text
        try:
            # Create empty messages list
            messages = []
            
            # Add system prompt if provided
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            
            # Add user prompt
            messages.append({"role": "user", "content": prompt})
            
            # Create options dictionary for Ollama
            options = {}
            # Add max tokens if specified
            if max_tokens:
                options["num_predict"] = max_tokens
            # Add temperature if specified
            if temperature is not None:
                options["temperature"] = temperature
            
            # Log the generation
            logger.debug(f"Generating text with model: {self.text_model}")
            
            # Call Ollama chat API
            response = ollama.chat(
                model=self.text_model,
                messages=messages,
                options=options,
                stream=stream
            )
            
            # Return full response if streaming, otherwise extract message content
            if stream:
                return response
            else:
                return response['message']['content']
            
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error generating text: {e}")
            # Re-raise exception
            raise
    
    # Analyze image using vision model
    def analyze_image(
        self,
        image_path: str,  # Path to image file
        prompt: str,  # Analysis prompt
        system_prompt: Optional[str] = None,  # Optional system context
        max_tokens: Optional[int] = None  # Optional token limit
    ) -> str:
        """
        Analyze image using llama3.2-vision model.
        
        Args:
            image_path: Path to the image file
            prompt: Analysis prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens to generate
            
        Returns:
            Analysis result
        """
        # Try to analyze image
        try:
            # Read and encode image to base64
            with open(image_path, "rb") as f:
                image_data = base64.b64encode(f.read()).decode("utf-8")
            
            # Create empty messages list
            messages = []
            
            # Add system prompt if provided
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            
            # Add user message with image
            messages.append({
                "role": "user",
                "content": prompt,
                "images": [image_data]  # Include encoded image
            })
            
            # Create options dictionary
            options = {}
            # Add max tokens if specified
            if max_tokens:
                options["num_predict"] = max_tokens
            
            # Log the analysis
            logger.debug(f"Analyzing image with model: {self.vision_model}")
            
            # Call Ollama chat API with image
            response = ollama.chat(
                model=self.vision_model,
                messages=messages,
                options=options
            )
            
            # Return the response content
            return response['message']['content']
            
        # Handle errors
        except Exception as e:
            # Log error with image path
            logger.error(f"Error analyzing image {image_path}: {e}")
            # Re-raise exception
            raise
    
    # Generate embeddings for text
    def get_embeddings(self, text: str) -> List[float]:
        """
        Generate embeddings for text using nomic-embed-text.
        
        Args:
            text: Input text
            
        Returns:
            Embedding vector
        """
        # Try to generate embeddings
        try:
            # Call Ollama embeddings API
            response = ollama.embeddings(
                model=self.embed_model,
                prompt=text
            )
            # Return the embedding vector
            return response['embedding']
            
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error generating embeddings: {e}")
            # Re-raise exception
            raise
    
    # Multi-turn chat interaction
    def chat(
        self,
        messages: List[Dict[str, str]],  # Chat history
        model: Optional[str] = None,  # Optional model override
        stream: bool = False  # Whether to stream response
    ) -> Any:
        """
        Multi-turn chat interaction.
        
        Args:
            messages: List of message dictionaries with 'role' and 'content'
            model: Model to use (defaults to text_model)
            stream: Whether to stream responses
            
        Returns:
            Chat response
        """
        # Try to perform chat
        try:
            # Use provided model or default text model
            model = model or self.text_model
            
            # Call Ollama chat API
            response = ollama.chat(
                model=model,
                messages=messages,
                stream=stream
            )
            
            # Return full response if streaming, otherwise extract message
            if stream:
                return response
            else:
                return response['message']['content']
                
        # Handle errors
        except Exception as e:
            # Log error
            logger.error(f"Error in chat: {e}")
            # Re-raise exception
            raise


# Create global singleton instance of OllamaClient
ollama_client = OllamaClient()
