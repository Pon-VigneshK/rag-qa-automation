"""Claude API client integration for cloud LLM interaction."""
# Import the official Anthropic SDK
import anthropic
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

# Map image file extensions to media types for the vision API
MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


# Define ClaudeClient class to wrap the Anthropic API
class ClaudeClient:
    """Wrapper for the Anthropic Claude API.

    Exposes the same method surface as the previous OllamaClient
    (generate_text, analyze_image, chat, check_models) so the rest of
    the application does not need to change.
    """

    # Initialize the Claude client with configuration
    def __init__(self, model: Optional[str] = None):
        """
        Initialize Claude client.

        Args:
            model: Claude model ID (defaults to settings.claude_model)
        """
        # The SDK resolves the key from ANTHROPIC_API_KEY if not passed explicitly
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key or None)
        # One Claude model serves both text generation and vision
        self.text_model = model or settings.claude_model
        self.vision_model = self.text_model
        # Embeddings run locally via sentence-transformers (Claude has no embeddings API)
        self.embed_model = settings.embed_model

        # Log initialization
        logger.info(f"Initialized Claude client: {self.text_model}")

    # Check if the API and embedding model are available
    def check_models(self) -> Dict[str, bool]:
        """
        Check if the Claude API is reachable and the local embedding model loads.

        Returns:
            Dictionary with model availability status
        """
        # Verify the API key works and the model exists
        try:
            self.client.models.retrieve(self.text_model)
            api_ok = True
        except Exception as e:
            logger.error(f"Claude API not reachable (check ANTHROPIC_API_KEY): {e}")
            api_ok = False

        # Verify the local embedding model can load and produce a vector
        try:
            from core.embeddings import get_embeddings
            embed_ok = len(get_embeddings().embed_query("ping")) > 0
        except Exception as e:
            logger.error(f"Embedding model unavailable: {e}")
            embed_ok = False

        # Vision and text are the same Claude model, so they share one status
        return {
            "vision": api_ok,
            "text": api_ok,
            "embed": embed_ok,
            "all_available": api_ok and embed_ok,
        }

    # Generate text using the Claude model
    def generate_text(
        self,
        prompt: str,  # The user prompt
        system_prompt: Optional[str] = None,  # Optional system context
        max_tokens: Optional[int] = None,  # Optional token limit
        temperature: Optional[float] = None,  # Ignored — not supported on this model
        stream: bool = False  # Whether to stream response
    ) -> Any:
        """
        Generate text using the Claude model.

        Args:
            prompt: User prompt
            system_prompt: System prompt for context
            max_tokens: Maximum tokens to generate
            temperature: Accepted for backward compatibility but ignored —
                sampling parameters are not supported on claude-opus-4-8
            stream: Whether to stream the response (returns a text generator)

        Returns:
            Generated text, or a generator of text chunks when streaming
        """
        try:
            # Build the request — adaptive thinking lets the model decide
            # how much to reason before answering
            kwargs: Dict[str, Any] = {
                "model": self.text_model,
                "max_tokens": max_tokens or settings.max_tokens,
                "thinking": {"type": "adaptive"},
                "messages": [{"role": "user", "content": prompt}],
            }
            if system_prompt:
                kwargs["system"] = system_prompt

            logger.debug(f"Generating text with model: {self.text_model}")

            # Return a generator of text chunks if streaming
            if stream:
                return self._stream_text(kwargs)

            # Otherwise return the full response text
            response = self.client.messages.create(**kwargs)
            return self._extract_text(response)

        except Exception as e:
            logger.error(f"Error generating text: {e}")
            raise

    # Analyze image using Claude's built-in vision
    def analyze_image(
        self,
        image_path: str,  # Path to image file
        prompt: str,  # Analysis prompt
        system_prompt: Optional[str] = None,  # Optional system context
        max_tokens: Optional[int] = None  # Optional token limit
    ) -> str:
        """
        Analyze image using Claude's vision capability.

        Args:
            image_path: Path to the image file
            prompt: Analysis prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens to generate

        Returns:
            Analysis result
        """
        try:
            # Read and encode image to base64
            with open(image_path, "rb") as f:
                image_data = base64.b64encode(f.read()).decode("utf-8")

            # Determine the media type from the file extension
            media_type = MEDIA_TYPES.get(Path(image_path).suffix.lower(), "image/png")

            # Build the request with image and text content blocks
            kwargs: Dict[str, Any] = {
                "model": self.vision_model,
                "max_tokens": max_tokens or settings.max_tokens,
                "thinking": {"type": "adaptive"},
                "messages": [{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": image_data,
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }],
            }
            if system_prompt:
                kwargs["system"] = system_prompt

            logger.debug(f"Analyzing image with model: {self.vision_model}")

            response = self.client.messages.create(**kwargs)
            return self._extract_text(response)

        except Exception as e:
            logger.error(f"Error analyzing image {image_path}: {e}")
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
            Chat response text, or a generator of text chunks when streaming
        """
        try:
            # Use provided model or default text model
            model = model or self.text_model

            # Claude takes the system prompt as a separate parameter,
            # not as a message in the conversation
            system_parts = [m["content"] for m in messages if m["role"] == "system"]
            chat_messages = [m for m in messages if m["role"] != "system"]

            kwargs: Dict[str, Any] = {
                "model": model,
                "max_tokens": settings.max_tokens,
                "thinking": {"type": "adaptive"},
                "messages": chat_messages,
            }
            if system_parts:
                kwargs["system"] = "\n\n".join(system_parts)

            # Return a generator of text chunks if streaming
            if stream:
                return self._stream_text(kwargs)

            response = self.client.messages.create(**kwargs)
            return self._extract_text(response)

        except Exception as e:
            logger.error(f"Error in chat: {e}")
            raise

    # Stream text chunks from the API
    def _stream_text(self, kwargs: Dict[str, Any]) -> Generator[str, None, None]:
        """Yield text chunks from a streaming request."""
        with self.client.messages.stream(**kwargs) as stream:
            for text in stream.text_stream:
                yield text

    # Extract text from a response
    @staticmethod
    def _extract_text(response: Any) -> str:
        """Join text blocks from the response (skips thinking blocks)."""
        return "".join(block.text for block in response.content if block.type == "text")


# Create global singleton instance of ClaudeClient
claude_client = ClaudeClient()
