"""Configuration management for QE AI System."""
# Import BaseSettings from pydantic_settings for configuration management
from pydantic_settings import BaseSettings
# Import Field from pydantic for field definitions
from pydantic import Field
# Import Optional type hint for optional fields
from typing import Optional


# Define a Settings class that inherits from BaseSettings to manage configuration
class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # OLLAMA CONFIGURATION SECTION - Settings for Ollama LLM server
    # Base URL for Ollama server (local instance running on port 11434)
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    # Vision model name for analyzing images and screenshots
    ollama_vision_model: str = Field(default="llama3.2-vision", alias="OLLAMA_VISION_MODEL")
    # Text generation model for generating content
    ollama_text_model: str = Field(default="llama3.1", alias="OLLAMA_TEXT_MODEL")
    # Embedding model for converting text to numerical vectors
    ollama_embed_model: str = Field(default="nomic-embed-text", alias="OLLAMA_EMBED_MODEL")
    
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
    
    # OPENMRS DEMO SITE CREDENTIALS SECTION
    # Base URL for the OpenMRS demo healthcare application
    openmrs_demo_url: str = Field(default="https://o3.openmrs.org/openmrs/spa", alias="OPENMRS_DEMO_URL")
    # Default username for OpenMRS demo site login
    openmrs_username: str = Field(default="admin", alias="OPENMRS_USERNAME")
    # Default password for OpenMRS demo site login
    openmrs_password: str = Field(default="Admin123", alias="OPENMRS_PASSWORD")
    
    # APPLICATION SETTINGS SECTION
    # Name of the QE AI Assistant application
    app_name: str = Field(default="QE AI Assistant", alias="APP_NAME")
    # Current version of the application
    app_version: str = Field(default="1.0.0", alias="APP_VERSION")
    # Logging level (INFO, DEBUG, WARNING, ERROR, CRITICAL)
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    # Maximum number of concurrent workers for parallel processing
    max_workers: int = Field(default=4, alias="MAX_WORKERS")
    
    # RAG (RETRIEVAL AUGMENTED GENERATION) SETTINGS SECTION
    # Number of top-k similar documents to retrieve from vector store
    top_k_results: int = Field(default=5, alias="TOP_K_RESULTS")
    # Minimum similarity threshold (0-1) for document retrieval
    similarity_threshold: float = Field(default=0.7, alias="SIMILARITY_THRESHOLD")
    # Size of text chunks when splitting documents for embedding
    chunk_size: int = Field(default=1000, alias="CHUNK_SIZE")
    # Number of characters to overlap between chunks for context preservation
    chunk_overlap: int = Field(default=200, alias="CHUNK_OVERLAP")
    
    # LLM (LANGUAGE MODEL) GENERATION SETTINGS SECTION
    # Maximum number of tokens to generate in a single response
    max_tokens: int = Field(default=2048, alias="MAX_TOKENS")
    # Temperature for sampling (0.0=deterministic, 1.0=creative)
    temperature: float = Field(default=0.7, alias="TEMPERATURE")
    
    # Inner Config class to specify how Pydantic should read configuration
    class Config:
        # Path to .env file for environment variables
        env_file = ".env"
        # Encoding of the .env file
        env_file_encoding = "utf-8"
        # Allow population by both field name and alias
        populate_by_name = True


# Create a global singleton instance of Settings to be imported throughout the application
settings = Settings()
