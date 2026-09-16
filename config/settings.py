"""Configuration management for QE AI System."""
# Import BaseSettings from pydantic_settings for configuration management
from pydantic_settings import BaseSettings, SettingsConfigDict
# Import Field from pydantic for field definitions
from pydantic import Field
# Import Optional type hint for optional fields
from typing import Optional


# Define a Settings class that inherits from BaseSettings to manage configuration
class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # AWS CONFIGURATION SECTION - Credentials and region for all AWS SDK calls
    # AWS region that hosts the Bedrock models (must have model access enabled)
    aws_region: str = Field(default="us-east-1", alias="AWS_REGION")
    # Optional named profile from ~/.aws/credentials (leave empty to use the default chain)
    aws_profile: Optional[str] = Field(default=None, alias="AWS_PROFILE")
    # Optional custom endpoint (VPC endpoint / FIPS endpoint / local test double)
    bedrock_endpoint_url: Optional[str] = Field(default=None, alias="BEDROCK_ENDPOINT_URL")

    # BEDROCK MODEL CONFIGURATION SECTION - Which models back each capability
    # Text generation model used for test cases, bug analysis and workflows
    bedrock_text_model_id: str = Field(
        default="us.anthropic.claude-opus-5", alias="BEDROCK_TEXT_MODEL_ID"
    )
    # Vision model used for screenshot analysis (Claude models are multimodal)
    bedrock_vision_model_id: str = Field(
        default="us.anthropic.claude-opus-5", alias="BEDROCK_VISION_MODEL_ID"
    )
    # Embedding model used to vectorise documents for the RAG knowledge base
    bedrock_embed_model_id: str = Field(
        default="amazon.titan-embed-text-v2:0", alias="BEDROCK_EMBED_MODEL_ID"
    )
    # Output dimension of the embedding model (Titan v2 supports 256 / 512 / 1024)
    bedrock_embed_dimensions: int = Field(default=1024, alias="BEDROCK_EMBED_DIMENSIONS")
    # Number of automatic retries botocore performs on throttling / transient errors
    bedrock_max_retries: int = Field(default=5, alias="BEDROCK_MAX_RETRIES")
    # Socket read timeout in seconds (long generations need a generous value)
    bedrock_read_timeout: int = Field(default=300, alias="BEDROCK_READ_TIMEOUT")
    # Newer Claude models reject sampling parameters - only send temperature when asked
    bedrock_use_temperature: bool = Field(default=False, alias="BEDROCK_USE_TEMPERATURE")

    # MCP CONFIGURATION SECTION - Model Context Protocol tool servers
    # Master switch for MCP: when false the app never spawns or contacts a tool server
    mcp_enabled: bool = Field(default=False, alias="MCP_ENABLED")
    # Path to the JSON file describing the MCP servers to connect to
    mcp_config_path: str = Field(default="./config/mcp_servers.json", alias="MCP_CONFIG_PATH")
    # Per-tool-call timeout in seconds
    mcp_tool_timeout: int = Field(default=60, alias="MCP_TOOL_TIMEOUT")
    # Maximum number of model/tool round trips before the agent loop gives up
    mcp_max_iterations: int = Field(default=6, alias="MCP_MAX_ITERATIONS")

    # CHROMADB CONFIGURATION SECTION - Settings for vector database
    # Directory where ChromaDB stores vector embeddings persistently
    chroma_persist_dir: str = Field(default="./data/chroma_db", alias="CHROMA_PERSIST_DIR")
    # Collection name for storing screenshot embeddings
    chroma_collection_screenshots: str = Field(default="screenshots", alias="CHROMA_COLLECTION_SCREENSHOTS")
    # Collection name for storing test case embeddings
    chroma_collection_testcases: str = Field(default="test_cases", alias="CHROMA_COLLECTION_TESTCASES")
    # Collection name for storing Jira ticket embeddings
    chroma_collection_jira: str = Field(default="jira_tickets", alias="CHROMA_COLLECTION_JIRA")
    # Collection name for storing requirements embeddings
    chroma_collection_requirements: str = Field(default="requirements", alias="CHROMA_COLLECTION_REQUIREMENTS")

    # OPENMRS DEMO SITE SECTION - Target application used for the demo data set
    # Base URL of the OpenMRS demo instance used for screenshot capture
    openmrs_demo_url: str = Field(default="https://o3.openmrs.org/openmrs/spa", alias="OPENMRS_DEMO_URL")
    # Username used to log into the demo instance
    openmrs_username: str = Field(default="admin", alias="OPENMRS_USERNAME")
    # Password used to log into the demo instance
    openmrs_password: str = Field(default="Admin123", alias="OPENMRS_PASSWORD")

    # APPLICATION SETTINGS SECTION - General application metadata
    # Display name of the application
    app_name: str = Field(default="QE AI Assistant", alias="APP_NAME")
    # Application version string
    app_version: str = Field(default="2.0.0", alias="APP_VERSION")
    # Logging verbosity
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    # Maximum worker threads for parallel processing
    max_workers: int = Field(default=4, alias="MAX_WORKERS")

    # RAG SETTINGS SECTION - Retrieval tuning knobs
    # Number of documents retrieved per collection
    top_k_results: int = Field(default=5, alias="TOP_K_RESULTS")
    # Minimum similarity a document needs to be included in the context
    similarity_threshold: float = Field(default=0.7, alias="SIMILARITY_THRESHOLD")
    # Character size of each document chunk
    chunk_size: int = Field(default=1000, alias="CHUNK_SIZE")
    # Character overlap between adjacent chunks
    chunk_overlap: int = Field(default=200, alias="CHUNK_OVERLAP")

    # LLM SETTINGS SECTION - Generation limits
    # Maximum tokens the model may generate in a single response
    max_tokens: int = Field(default=8192, alias="MAX_TOKENS")
    # Sampling temperature (only sent when BEDROCK_USE_TEMPERATURE is true)
    temperature: float = Field(default=0.7, alias="TEMPERATURE")

    # How settings are loaded
    model_config = SettingsConfigDict(
        # Load values from a .env file in the project root
        env_file=".env",
        # Read the .env file as UTF-8
        env_file_encoding="utf-8",
        # Allow populating fields by their Python name as well as their alias
        populate_by_name=True,
        # Ignore unrelated environment variables instead of raising
        extra="ignore",
    )


# Create a single settings instance shared by the whole application
settings = Settings()
