"""Amazon Bedrock client integration for managed LLM inference."""
# Import boto3 to talk to the AWS APIs
import boto3
# Import botocore Config to tune retries and timeouts
from botocore.config import Config as BotoConfig
# Import botocore exceptions so failures can be reported with useful messages
from botocore.exceptions import ClientError, BotoCoreError
# Import typing helpers for readable signatures
from typing import Optional, List, Dict, Any
# Import json for the embedding InvokeModel payloads
import json
# Import Path for file handling
from pathlib import Path
# Import application settings
from config.settings import settings
# Import the shared logger factory
from utils.logger import get_logger

# Create a logger bound to this module
logger = get_logger(__name__)

# Map file extensions to the image format strings the Converse API expects
IMAGE_FORMATS = {
    ".png": "png",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".gif": "gif",
    ".webp": "webp",
}


class BedrockClient:
    """Wrapper around the Amazon Bedrock runtime APIs.

    Text and vision requests use the Converse API so a single request shape works
    across model families and supports tool (function) calling. Embeddings use
    InvokeModel because embedding models are not Converse-compatible.
    """

    def __init__(
        self,
        region: Optional[str] = None,  # Optional region override
        profile: Optional[str] = None  # Optional named AWS profile override
    ):
        """
        Initialize the Bedrock client.

        Args:
            region: AWS region hosting Bedrock (defaults to settings)
            profile: Named AWS profile to use (defaults to settings/default chain)
        """
        # Resolve the region from the argument or the application settings
        self.region = region or settings.aws_region
        # Resolve the profile from the argument or the application settings
        self.profile = profile or settings.aws_profile
        # Store the configured model identifiers
        self.text_model = settings.bedrock_text_model_id
        self.vision_model = settings.bedrock_vision_model_id
        self.embed_model = settings.bedrock_embed_model_id
        # Store the embedding dimension so callers can size fallback vectors
        self.embed_dimensions = settings.bedrock_embed_dimensions
        # Clients are created lazily so importing this module never needs credentials
        self._runtime = None
        self._control = None
        # Log the configuration for troubleshooting
        logger.info(f"Initialized Bedrock client in region {self.region}")

    def _boto_config(self) -> BotoConfig:
        """Build the botocore config with adaptive retries and long read timeouts."""
        # Adaptive retry mode backs off automatically when Bedrock throttles us
        return BotoConfig(
            retries={"max_attempts": settings.bedrock_max_retries, "mode": "adaptive"},
            read_timeout=settings.bedrock_read_timeout,
            connect_timeout=15,
        )

    def _session(self) -> boto3.Session:
        """Create a boto3 session honouring the optional named profile."""
        # Use the named profile when one is configured, otherwise the default chain
        if self.profile:
            return boto3.Session(profile_name=self.profile, region_name=self.region)
        return boto3.Session(region_name=self.region)

    @property
    def runtime(self):
        """Lazily created bedrock-runtime client used for inference calls."""
        # Only build the client the first time inference is actually requested
        if self._runtime is None:
            self._runtime = self._session().client(
                "bedrock-runtime",
                config=self._boto_config(),
                endpoint_url=settings.bedrock_endpoint_url or None,
            )
        return self._runtime

    @property
    def control(self):
        """Lazily created bedrock control-plane client used to list models."""
        # The control plane is only needed by the status page, so build it on demand
        if self._control is None:
            self._control = self._session().client("bedrock", config=self._boto_config())
        return self._control

    def _inference_config(
        self,
        max_tokens: Optional[int] = None,  # Optional token limit override
        temperature: Optional[float] = None  # Optional temperature override
    ) -> Dict[str, Any]:
        """Build the Converse inferenceConfig block."""
        # Always send a token ceiling so responses are never truncated by a tiny default
        config: Dict[str, Any] = {"maxTokens": max_tokens or settings.max_tokens}
        # Newer Claude models reject sampling parameters, so temperature is opt-in
        if settings.bedrock_use_temperature:
            config["temperature"] = settings.temperature if temperature is None else temperature
        return config

    def _converse(
        self,
        model_id: str,  # Bedrock model or inference profile ID
        messages: List[Dict[str, Any]],  # Converse-formatted message list
        system_prompt: Optional[str] = None,  # Optional system instructions
        max_tokens: Optional[int] = None,  # Optional token limit
        temperature: Optional[float] = None,  # Optional temperature
        tool_config: Optional[Dict[str, Any]] = None,  # Optional tool definitions
        additional_fields: Optional[Dict[str, Any]] = None  # Model-specific extras
    ) -> Dict[str, Any]:
        """
        Call the Bedrock Converse API and return the raw response.

        Args:
            model_id: Model or inference profile identifier
            messages: Conversation in Converse format
            system_prompt: Optional system instructions
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature (only used when enabled in settings)
            tool_config: Optional Converse toolConfig for tool calling
            additional_fields: Extra model-specific request fields

        Returns:
            The raw Converse response dictionary
        """
        # Assemble the request keyword arguments
        kwargs: Dict[str, Any] = {
            "modelId": model_id,
            "messages": messages,
            "inferenceConfig": self._inference_config(max_tokens, temperature),
        }
        # Converse takes the system prompt as a list of content blocks
        if system_prompt:
            kwargs["system"] = [{"text": system_prompt}]
        # Attach tool definitions when the caller wants tool calling
        if tool_config:
            kwargs["toolConfig"] = tool_config
        # Pass through any model-specific fields (for example reasoning configuration)
        if additional_fields:
            kwargs["additionalModelRequestFields"] = additional_fields

        try:
            # Issue the request to the Bedrock runtime
            return self.runtime.converse(**kwargs)
        except ClientError as e:
            # Pull out the error code so we can react to specific failures
            code = e.response.get("Error", {}).get("Code", "")
            message = e.response.get("Error", {}).get("Message", str(e))
            # Some model families reject sampling parameters - retry once without them
            if code == "ValidationException" and "temperature" in message.lower():
                logger.warning(
                    f"{model_id} rejected the temperature parameter - retrying without it"
                )
                kwargs["inferenceConfig"].pop("temperature", None)
                return self.runtime.converse(**kwargs)
            # An access denied error almost always means model access is not enabled
            if code == "AccessDeniedException":
                logger.error(
                    f"Access denied for {model_id}. Enable model access for this model "
                    f"in the Bedrock console for region {self.region}."
                )
            logger.error(f"Bedrock Converse error ({code}) for {model_id}: {message}")
            raise
        except BotoCoreError as e:
            # Network / credential problems surface as BotoCoreError subclasses
            logger.error(f"Could not reach Bedrock in {self.region}: {e}")
            raise

    @staticmethod
    def extract_text(response: Dict[str, Any]) -> str:
        """
        Concatenate every text block from a Converse response.

        Args:
            response: Raw Converse response

        Returns:
            The response text (empty string when the model returned no text)
        """
        # Walk the assistant message content and keep the text blocks
        blocks = response.get("output", {}).get("message", {}).get("content", [])
        return "".join(block["text"] for block in blocks if "text" in block).strip()

    def converse(
        self,
        messages: List[Dict[str, Any]],  # Converse-formatted messages
        system_prompt: Optional[str] = None,  # Optional system instructions
        model_id: Optional[str] = None,  # Optional model override
        max_tokens: Optional[int] = None,  # Optional token limit
        temperature: Optional[float] = None,  # Optional temperature
        tool_config: Optional[Dict[str, Any]] = None  # Optional tool definitions
    ) -> Dict[str, Any]:
        """
        Public low-level Converse call used by the tool-calling agent loop.

        Args:
            messages: Conversation in Converse format
            system_prompt: Optional system instructions
            model_id: Model to use (defaults to the text model)
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            tool_config: Optional Converse toolConfig

        Returns:
            The raw Converse response dictionary
        """
        # Delegate to the internal helper with the resolved model
        return self._converse(
            model_id=model_id or self.text_model,
            messages=messages,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            tool_config=tool_config,
        )

    def generate_text(
        self,
        prompt: str,  # The user prompt
        system_prompt: Optional[str] = None,  # Optional system context
        max_tokens: Optional[int] = None,  # Optional token limit
        temperature: Optional[float] = None,  # Optional sampling temperature
        stream: bool = False  # Whether to stream the response
    ) -> Any:
        """
        Generate text with the configured Bedrock text model.

        Args:
            prompt: User prompt
            system_prompt: System prompt for context
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature (0.0-1.0)
            stream: Whether to return a generator of text chunks

        Returns:
            Generated text, or a generator of text chunks when streaming
        """
        # Wrap the prompt in the Converse message structure
        messages = [{"role": "user", "content": [{"text": prompt}]}]

        # Streaming responses are returned as a generator of text fragments
        if stream:
            return self.stream_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
            )

        # Log which model is handling the request
        logger.debug(f"Generating text with model: {self.text_model}")
        # Send the request and pull the text out of the response
        response = self._converse(
            model_id=self.text_model,
            messages=messages,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return self.extract_text(response)

    def stream_text(
        self,
        prompt: str,  # The user prompt
        system_prompt: Optional[str] = None,  # Optional system context
        max_tokens: Optional[int] = None,  # Optional token limit
        temperature: Optional[float] = None  # Optional sampling temperature
    ):
        """
        Stream generated text chunk by chunk using ConverseStream.

        Args:
            prompt: User prompt
            system_prompt: System prompt for context
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Yields:
            Text fragments as the model produces them
        """
        # Build the request arguments the same way as a non-streaming call
        kwargs: Dict[str, Any] = {
            "modelId": self.text_model,
            "messages": [{"role": "user", "content": [{"text": prompt}]}],
            "inferenceConfig": self._inference_config(max_tokens, temperature),
        }
        # Attach the system prompt when one was supplied
        if system_prompt:
            kwargs["system"] = [{"text": system_prompt}]

        try:
            # Open the streaming response
            response = self.runtime.converse_stream(**kwargs)
            # Walk the event stream and yield each text delta
            for event in response["stream"]:
                delta = event.get("contentBlockDelta", {}).get("delta", {})
                if "text" in delta:
                    yield delta["text"]
        except (ClientError, BotoCoreError) as e:
            logger.error(f"Error streaming text: {e}")
            raise

    def analyze_image(
        self,
        image_path: str,  # Path to image file
        prompt: str,  # Analysis prompt
        system_prompt: Optional[str] = None,  # Optional system context
        max_tokens: Optional[int] = None  # Optional token limit
    ) -> str:
        """
        Analyze an image with the configured Bedrock vision model.

        Args:
            image_path: Path to the image file
            prompt: Analysis prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens to generate

        Returns:
            Analysis result text
        """
        # Resolve the path so the suffix and bytes can be read
        path = Path(image_path)
        # Look up the Converse image format from the file extension
        image_format = IMAGE_FORMATS.get(path.suffix.lower())
        # Reject formats Bedrock cannot accept rather than failing inside the API
        if image_format is None:
            raise ValueError(
                f"Unsupported image type '{path.suffix}'. "
                f"Supported types: {', '.join(sorted(IMAGE_FORMATS))}"
            )

        try:
            # Converse takes raw image bytes, not base64 - boto3 encodes them for us
            image_bytes = path.read_bytes()
            # Build a single user message holding the image followed by the prompt
            messages = [{
                "role": "user",
                "content": [
                    {"image": {"format": image_format, "source": {"bytes": image_bytes}}},
                    {"text": prompt},
                ],
            }]
            # Log which model is handling the image
            logger.debug(f"Analyzing image with model: {self.vision_model}")
            # Send the request to the vision model
            response = self._converse(
                model_id=self.vision_model,
                messages=messages,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
            )
            return self.extract_text(response)
        except (ClientError, BotoCoreError, OSError) as e:
            logger.error(f"Error analyzing image {image_path}: {e}")
            raise

    def _embed_payload(self, text: str) -> str:
        """Build the InvokeModel body for the configured embedding model."""
        # Cohere embedding models take a list of texts and an input type
        if self.embed_model.startswith("cohere."):
            return json.dumps({"texts": [text], "input_type": "search_document"})
        # Titan v2 supports an explicit output dimension and normalisation
        if "titan-embed-text-v2" in self.embed_model:
            return json.dumps({
                "inputText": text,
                "dimensions": self.embed_dimensions,
                "normalize": True,
            })
        # Titan v1 and other Amazon embedding models only take the raw text
        return json.dumps({"inputText": text})

    @staticmethod
    def _parse_embedding(model_id: str, body: Dict[str, Any]) -> List[float]:
        """Pull the embedding vector out of a model-specific response body."""
        # Cohere returns a list of vectors, one per input text
        if model_id.startswith("cohere."):
            return body["embeddings"][0]
        # Amazon Titan returns a single vector under "embedding"
        return body["embedding"]

    def get_embeddings(self, text: str) -> List[float]:
        """
        Generate an embedding vector for a piece of text.

        Args:
            text: Input text

        Returns:
            Embedding vector
        """
        try:
            # Invoke the embedding model with the model-specific request body
            response = self.runtime.invoke_model(
                modelId=self.embed_model,
                body=self._embed_payload(text),
                accept="application/json",
                contentType="application/json",
            )
            # Parse the streaming body into a dictionary
            body = json.loads(response["body"].read())
            # Extract the vector in the shape this model family uses
            return self._parse_embedding(self.embed_model, body)
        except (ClientError, BotoCoreError, KeyError, ValueError) as e:
            logger.error(f"Error generating embeddings: {e}")
            raise

    def chat(
        self,
        messages: List[Dict[str, str]],  # Chat history
        model: Optional[str] = None,  # Optional model override
        system_prompt: Optional[str] = None,  # Optional system context
        stream: bool = False  # Whether to stream the response
    ) -> Any:
        """
        Multi-turn chat interaction.

        Args:
            messages: List of message dictionaries with 'role' and 'content'
            model: Model to use (defaults to the text model)
            system_prompt: Optional system instructions
            stream: Whether to stream the response

        Returns:
            The assistant reply text, or a generator when streaming
        """
        try:
            # Translate the simple chat history into Converse message blocks,
            # dropping any system turns because Converse carries them separately
            converse_messages = []
            for message in messages:
                if message["role"] == "system":
                    system_prompt = system_prompt or message["content"]
                    continue
                converse_messages.append({
                    "role": message["role"],
                    "content": [{"text": message["content"]}],
                })

            # Streaming chat replays the last user turn through the streaming API
            if stream:
                return self.stream_text(
                    prompt=converse_messages[-1]["content"][0]["text"],
                    system_prompt=system_prompt,
                )

            # Send the whole conversation to Bedrock
            response = self._converse(
                model_id=model or self.text_model,
                messages=converse_messages,
                system_prompt=system_prompt,
            )
            return self.extract_text(response)
        except (ClientError, BotoCoreError, IndexError, KeyError) as e:
            logger.error(f"Error in chat: {e}")
            raise

    def available_model_ids(self) -> List[str]:
        """
        List every foundation model and inference profile this account can call.

        Returns:
            Sorted list of model IDs and inference profile IDs
        """
        # Collect identifiers from both the model catalogue and the profile catalogue
        identifiers = set()

        try:
            # Foundation models are the single-region model IDs
            for model in self.control.list_foundation_models().get("modelSummaries", []):
                identifiers.add(model["modelId"])
        except (ClientError, BotoCoreError) as e:
            logger.warning(f"Could not list foundation models: {e}")

        try:
            # Inference profiles are the cross-region IDs such as us.anthropic.*
            paginator = self.control.get_paginator("list_inference_profiles")
            for page in paginator.paginate():
                for profile in page.get("inferenceProfileSummaries", []):
                    identifiers.add(profile["inferenceProfileId"])
        except (ClientError, BotoCoreError, KeyError) as e:
            logger.warning(f"Could not list inference profiles: {e}")

        return sorted(identifiers)

    def check_models(self) -> Dict[str, Any]:
        """
        Check that the configured models exist in this account and region.

        Returns:
            Dictionary with per-capability availability status
        """
        try:
            # Fetch everything the account is allowed to see
            available = set(self.available_model_ids())

            # An empty catalogue means the listing calls failed - report unknown
            if not available:
                return {
                    "vision": False,
                    "text": False,
                    "embed": False,
                    "all_available": False,
                    "error": "Could not list Bedrock models - check credentials and IAM policy",
                }

            # Report availability per capability
            return {
                "vision": self.vision_model in available,
                "text": self.text_model in available,
                "embed": self.embed_model in available,
                "all_available": all(
                    model in available
                    for model in (self.vision_model, self.text_model, self.embed_model)
                ),
                "available_count": len(available),
            }
        except Exception as e:
            logger.error(f"Error checking models: {e}")
            return {
                "vision": False,
                "text": False,
                "embed": False,
                "all_available": False,
                "error": str(e),
            }

    def verify_access(self) -> Dict[str, Any]:
        """
        Make a minimal live call to each configured model to prove access works.

        Model access can be listed but still denied by IAM or by the model access
        settings, so this performs a real (tiny) request against each model.

        Returns:
            Dictionary mapping each capability to True or an error string
        """
        # Start with an empty report that is filled in below
        report: Dict[str, Any] = {}

        try:
            # A one-token generation is the cheapest possible proof of text access
            self._converse(
                model_id=self.text_model,
                messages=[{"role": "user", "content": [{"text": "ping"}]}],
                max_tokens=1,
            )
            report["text"] = True
        except Exception as e:
            report["text"] = str(e)

        try:
            # Embedding a single short string proves embedding access
            self.get_embeddings("ping")
            report["embed"] = True
        except Exception as e:
            report["embed"] = str(e)

        # The vision model shares the text path, so reuse that result when they match
        if self.vision_model == self.text_model:
            report["vision"] = report["text"]
        else:
            try:
                self._converse(
                    model_id=self.vision_model,
                    messages=[{"role": "user", "content": [{"text": "ping"}]}],
                    max_tokens=1,
                )
                report["vision"] = True
            except Exception as e:
                report["vision"] = str(e)

        return report


# Create a global client instance used across the application
bedrock_client = BedrockClient()
