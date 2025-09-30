"""
Configuration management module using python-configuration.

This module provides a flexible configuration system that:
- Loads configuration from environment variables (highest precedence)
- Loads configuration from a local JSON file (lower precedence)
- Supports nested configuration structures
- Provides type hints and validation through Pydantic
- Allows for easy extension with new configuration parameters
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Type, TypeVar, Union
from functools import lru_cache
from enum import Enum

from config import Configuration, config_from_dict, config_from_env, config_from_json
from pydantic import BaseModel, Field, ValidationError, ConfigDict


T = TypeVar('T', bound=BaseModel)


# LLM Provider enumeration
class LLMProvider(str, Enum):
    """Supported LLM providers."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    COHERE = "cohere"
    AZURE = "azure"
    BEDROCK = "bedrock"
    VERTEX = "vertex"
    GROQ = "groq"
    DEEPSEEK = "deepseek"
    MISTRAL = "mistral"
    TOGETHER = "together"
    REPLICATE = "replicate"
    HUGGINGFACE = "huggingface"
    OLLAMA = "ollama"
    LMSTUDIO = "lmstudio"
    LLAMACPP = "llamacpp"
    OPENAI_COMPATIBLE = "openai_compatible"


class TextChunkingConfig(BaseModel):
    """Text chunking configuration settings."""

    strategy: str = Field(default="recursive", description="Chunking strategy: 'recursive', 'semantic', or 'token'")
    chunk_size: int = Field(default=1000, description="Target chunk size in characters or tokens")
    chunk_overlap: int = Field(default=200, description="Overlap between chunks in characters or tokens")
    separators: Optional[List[str]] = Field(
        default=["\n\n", "\n", ". ", "! ", "? ", "; ", ": ", " ", ""],
        description="Separators for recursive splitting"
    )
    length_function: str = Field(default="len", description="Function to calculate text length: 'len' or 'tiktoken'")
    keep_separator: bool = Field(default=True, description="Keep separator in chunks")
    strip_whitespace: bool = Field(default=True, description="Strip whitespace from chunks")
    min_chunk_size: int = Field(default=100, description="Minimum chunk size to keep")
    semantic_breakpoint_threshold_type: str = Field(
        default="percentile",
        description="Semantic chunking breakpoint threshold type: 'percentile', 'standard_deviation', or 'interquartile'"
    )
    semantic_breakpoint_threshold_amount: float = Field(
        default=0.95,
        description="Semantic chunking breakpoint threshold amount"
    )
    semantic_buffer_size: int = Field(default=1, description="Buffer size for semantic chunking")
    model_name: Optional[str] = Field(default="gpt-4o-mini", description="Model for token counting")


class VectorStoreConfig(BaseModel):
    """Vector store configuration settings."""

    provider: str = Field(default="chromadb", description="Vector store provider")
    persist_directory: str = Field(default="./data/chroma", description="Persistence directory")
    collection_name: str = Field(default="arxiv_papers", description="Collection name")
    embedding_model: str = Field(default="text-embedding-ada-002", description="Embedding model")


class LLMClientConfig(BaseModel):
    """LLM client configuration for API connections."""
    model_config = ConfigDict(extra="allow")

    provider: LLMProvider = Field(default=LLMProvider.OPENAI, description="LLM provider")
    api_url: Optional[str] = Field(default=None, description="API endpoint URL")
    api_key: Optional[str] = Field(default=None, description="API key for authentication")
    api_base: Optional[str] = Field(default=None, description="Base URL for API")
    api_version: Optional[str] = Field(default=None, description="API version")
    organization_id: Optional[str] = Field(default=None, description="Organization identifier")
    project_id: Optional[str] = Field(default=None, description="Project identifier")
    region: Optional[str] = Field(default=None, description="Service region")
    timeout: float = Field(default=60.0, gt=0, description="Request timeout in seconds")
    max_retries: int = Field(default=3, ge=0, description="Maximum retry attempts")
    custom_headers: Dict[str, str] = Field(default_factory=dict, description="Custom HTTP headers")
    proxy: Optional[str] = Field(default=None, description="Proxy URL")
    verify_ssl: bool = Field(default=True, description="Verify SSL certificates")


class StructuredOutputConfig(BaseModel):
    """Configuration for structured LLM outputs."""
    model_config = ConfigDict(extra="forbid")

    schema_model: Optional[Type[BaseModel]] = Field(default=None, description="Pydantic model for structured output")
    strict: bool = Field(default=True, description="Enforce strict schema compliance")
    max_retries: int = Field(default=3, ge=0, description="Maximum retries for schema validation")
    include_raw: bool = Field(default=False, description="Include raw response in output")


class CompletionConfig(BaseModel):
    """Configuration for LLM text completion."""
    model_config = ConfigDict(extra="allow")

    model: str = Field(default="gpt-4o-mini", description="Model identifier")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="Sampling temperature")
    max_tokens: Optional[int] = Field(default=None, gt=0, description="Maximum tokens to generate")
    top_p: float = Field(default=1.0, ge=0.0, le=1.0, description="Nucleus sampling parameter")
    frequency_penalty: float = Field(default=0.0, ge=-2.0, le=2.0, description="Frequency penalty")
    presence_penalty: float = Field(default=0.0, ge=-2.0, le=2.0, description="Presence penalty")
    stop: Optional[Union[str, List[str]]] = Field(default=None, description="Stop sequences")
    stream: bool = Field(default=False, description="Stream the response")
    seed: Optional[int] = Field(default=None, description="Random seed for reproducibility")
    response_format: Optional[Dict[str, Any]] = Field(default=None, description="Response format specification")
    tools: Optional[List[Dict[str, Any]]] = Field(default=None, description="Available tools for the model to use")
    tool_choice: Optional[Union[str, Dict[str, Any]]] = Field(default=None, description="Tool choice strategy")


class EmbeddingConfig(BaseModel):
    """Configuration for text embeddings."""
    model_config = ConfigDict(extra="allow")

    model: str = Field(default="text-embedding-ada-002", description="Embedding model identifier")
    dimensions: Optional[int] = Field(default=None, gt=0, description="Embedding dimensions")
    encoding_format: str = Field(default="float", description="Encoding format for embeddings")
    batch_size: int = Field(default=100, gt=0, description="Batch size for embedding generation")


class LLMConfig(BaseModel):
    """Complete LLM configuration combining client, completion, and embedding settings."""

    # Client configuration
    client: LLMClientConfig = Field(default_factory=LLMClientConfig, description="Client connection settings")

    # Completion configuration
    completion: CompletionConfig = Field(default_factory=CompletionConfig, description="Text completion settings")

    # Embedding configuration
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig, description="Embedding generation settings")

    # Structured output configuration (optional)
    structured_output: Optional[StructuredOutputConfig] = Field(default=None, description="Structured output settings")


class ProcessingConfig(BaseModel):
    """Document processing configuration."""

    batch_size: int = Field(default=10, description="Batch size for processing")
    max_workers: int = Field(default=4, description="Maximum number of worker threads")
    pdf_extract_images: bool = Field(default=False, description="Extract images from PDFs")
    pdf_extract_tables: bool = Field(default=True, description="Extract tables from PDFs")
    cache_directory: str = Field(default="./data/cache", description="Cache directory for processed documents")


class ArxivConfig(BaseModel):
    """ArXiv fetcher configuration."""

    cache_dir: str = Field(default="./data/arxiv_cache", description="Cache directory for ArXiv data")
    pdf_dir: str = Field(default="./data/pdfs", description="Directory to store downloaded PDFs")
    rate_limit_delay: float = Field(default=3.0, description="Delay between ArXiv API requests in seconds")
    max_results: int = Field(default=100, description="Maximum results for search queries")
    page_size: int = Field(default=50, description="Page size for API requests")
    num_retries: int = Field(default=5, description="Number of retries for failed requests")


class APIConfig(BaseModel):
    """API server configuration."""

    host: str = Field(default="0.0.0.0", description="API server host")
    port: int = Field(default=8000, description="API server port")
    reload: bool = Field(default=False, description="Enable auto-reload for development")
    cors_origins: list[str] = Field(default=["*"], description="CORS allowed origins")
    api_key: Optional[str] = Field(default=None, description="API key for authentication")
    rate_limit: Optional[int] = Field(default=None, description="Rate limit per minute")


class LoggingConfig(BaseModel):
    """Logging configuration."""

    level: str = Field(default="INFO", description="Logging level")
    format: str = Field(
        default="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        description="Log format string"
    )
    file: Optional[str] = Field(default=None, description="Log file path")
    max_file_size: int = Field(default=10485760, description="Maximum log file size in bytes")
    backup_count: int = Field(default=5, description="Number of backup log files to keep")


class ToolsConfig(BaseModel):
    """Configuration for tool usage in conversations."""

    enabled: bool = Field(default=True, description="Enable tool usage in conversations")
    max_iterations: int = Field(default=10, ge=1, le=20, description="Maximum tool execution iterations")
    parallel_execution: bool = Field(default=False, description="Execute multiple tools in parallel")


class SearxConfig(BaseModel):
    """Searx server configuration."""

    enabled: bool = Field(default=True, description="Enable Searx integration")
    url: str = Field(default="http://localhost:8080", description="Searx server URL")
    timeout: int = Field(default=60, description="Request timeout in seconds")


class GraphStoreConfig(BaseModel):
    """ArangoDB graph store configuration settings."""

    enabled: bool = Field(default=True, description="Enable graph store functionality")
    host: str = Field(default="localhost", description="ArangoDB host")
    port: int = Field(default=8529, description="ArangoDB port")
    username: str = Field(default="root", description="ArangoDB username")
    password: str = Field(default="changeme", description="ArangoDB password")
    database: str = Field(default="minerva", description="ArangoDB database name")
    url: Optional[str] = Field(default=None, description="Full ArangoDB URL (overrides host/port)")

    # Graph configuration
    graph_name: str = Field(default="paper_knowledge_graph", description="Name of the graph")

    # Document collection names
    papers_collection: str = Field(default="papers", description="Papers document collection")
    authors_collection: str = Field(default="authors", description="Authors document collection")
    concepts_collection: str = Field(default="concepts", description="Concepts document collection")
    references_collection: str = Field(default="references", description="References document collection")
    datasets_collection: str = Field(default="datasets", description="Datasets document collection")
    source_code_collection: str = Field(default="source_code", description="Source code document collection")

    # Edge collection names
    cites_collection: str = Field(default="cites", description="Citation edge collection (paper -> paper)")
    authored_by_collection: str = Field(default="authored_by", description="Authorship edge collection (paper -> author)")
    references_concept_collection: str = Field(default="references_concept", description="Concept reference edge collection (paper -> concept)")
    related_to_collection: str = Field(default="related_to", description="Related papers edge collection (paper -> paper)")
    uses_dataset_collection: str = Field(default="uses_dataset", description="Paper-to-dataset usage edge collection (paper -> dataset)")
    provides_code_collection: str = Field(default="provides_code", description="Paper-to-code edge collection (paper -> source_code)")
    concept_related_collection: str = Field(default="concept_related", description="Concept-to-concept relationship edge collection (concept -> concept)")
    contradicts_collection: str = Field(default="contradicts", description="Paper contradicts paper edge collection (paper -> paper)")
    builds_upon_collection: str = Field(default="builds_upon", description="Paper builds upon paper edge collection (paper -> paper)")
    cites_reference_collection: str = Field(default="cites_reference", description="Paper cites reference edge collection (paper -> reference)")

    # Connection settings
    verify_ssl: bool = Field(default=True, description="Verify SSL certificates")
    timeout: int = Field(default=60, description="Request timeout in seconds")
    max_retries: int = Field(default=3, description="Maximum retry attempts")


class HybridSearchConfig(BaseModel):
    """Hybrid search configuration for combining vector and graph retrieval."""

    enabled: bool = Field(default=True, description="Enable hybrid search (requires graph store)")
    fusion_method: str = Field(
        default="rrf",
        description="Result fusion method: 'rrf' (Reciprocal Rank Fusion) or 'weighted'"
    )
    vector_weight: float = Field(
        default=0.6,
        ge=0.0,
        le=1.0,
        description="Weight for vector search results (used in weighted fusion)"
    )
    graph_weight: float = Field(
        default=0.4,
        ge=0.0,
        le=1.0,
        description="Weight for graph search results (used in weighted fusion)"
    )
    rrf_k: int = Field(
        default=60,
        ge=1,
        description="K constant for Reciprocal Rank Fusion algorithm"
    )
    default_n_results: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Default number of results to return"
    )
    query_expansion_enabled: bool = Field(
        default=False,
        description="Enable LLM-based query expansion for better retrieval (disabled by default - can generate bad queries)"
    )
    query_expansion_max_queries: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum number of expanded queries to generate"
    )
    query_expansion_min_weight: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Minimum weight threshold for including expanded queries"
    )


class AppConfig(BaseModel):
    """Main application configuration."""

    app_name: str = Field(default="Minerva", description="Application name")
    environment: str = Field(default="development", description="Environment (development/staging/production)")
    debug: bool = Field(default=False, description="Debug mode")
    data_directory: str = Field(default="./data", description="Main data directory")

    # Sub-configurations
    vector_store: VectorStoreConfig = Field(default_factory=VectorStoreConfig)
    graph_store: GraphStoreConfig = Field(default_factory=GraphStoreConfig)
    hybrid_search: HybridSearchConfig = Field(default_factory=HybridSearchConfig)
    text_chunking: TextChunkingConfig = Field(default_factory=TextChunkingConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    processing: ProcessingConfig = Field(default_factory=ProcessingConfig)
    arxiv: ArxivConfig = Field(default_factory=ArxivConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    tools: ToolsConfig = Field(default_factory=ToolsConfig)
    searx: SearxConfig = Field(default_factory=SearxConfig)


class ConfigManager:
    """
    Configuration manager that handles loading and merging configurations
    from multiple sources with proper precedence.
    """

    def __init__(
        self,
        config_file: Optional[str] = None,
        env_prefix: str = "ARXIV_RAG_",
        config_class: Type[T] = AppConfig,
    ):
        """
        Initialize the configuration manager.

        Args:
            config_file: Path to JSON configuration file (default: ./config.json)
            env_prefix: Prefix for environment variables
            config_class: Pydantic model class for configuration validation
        """
        self.config_file = config_file or "./config.json"
        self.env_prefix = env_prefix
        self.config_class = config_class
        self._raw_config: Optional[Configuration] = None
        self._validated_config: Optional[T] = None

    def load(self) -> T:
        """
        Load configuration from all sources and merge them.

        Returns:
            Validated configuration object

        Raises:
            ValidationError: If configuration validation fails
        """
        config_dict = {}

        # Load from JSON file if it exists
        config_path = Path(self.config_file)
        if config_path.exists():
            try:
                json_config = config_from_json(str(config_path), read_from_file=True)
                json_dict = self._to_dict(json_config)
                # Expand environment variable placeholders in JSON values
                self._expand_env_vars(json_dict)
                config_dict.update(json_dict)
            except Exception as e:
                print(f"Warning: Could not load config from {self.config_file}: {e}")

        # Load from environment variables (takes precedence)
        env_config = config_from_env(prefix=self.env_prefix, separator='__')
        env_dict = self._to_dict(env_config)

        # Deep merge environment config over JSON config
        self._deep_merge(config_dict, env_dict)

        # Store as Configuration object
        self._raw_config = config_from_dict(config_dict)

        # Validate with Pydantic
        self._validated_config = self.config_class(**config_dict)

        return self._validated_config

    def _to_dict(self, config: Configuration) -> Dict[str, Any]:
        """
        Convert Configuration object to dictionary.

        Args:
            config: Configuration object

        Returns:
            Dictionary representation of configuration
        """
        result = {}
        for key in config.keys():
            # Use bracket notation instead of .get() to access nested Configuration objects
            try:
                value = config[key]
            except (KeyError, TypeError):
                value = config.get(key)

            if isinstance(value, Configuration):
                # Recursively convert nested Configuration objects
                nested = self._to_dict(value)
                result[key] = nested
            elif isinstance(value, dict):
                # Already a dict, use as-is
                result[key] = value
            elif value is not None:
                result[key] = value

        return result

    def _expand_env_vars(self, config_dict: Dict[str, Any]) -> None:
        """
        Recursively expand environment variable placeholders in config values.

        Args:
            config_dict: Dictionary to expand environment variables in
        """
        import re

        for key, value in config_dict.items():
            if isinstance(value, dict):
                self._expand_env_vars(value)
            elif isinstance(value, str):
                # Match ${VAR_NAME} or $VAR_NAME patterns
                def replace_env_var(match):
                    var_name = match.group(1)
                    return os.environ.get(var_name, match.group(0))

                # Replace ${VAR_NAME} patterns
                config_dict[key] = re.sub(r'\$\{([^}]+)\}', replace_env_var, value)
                # Replace $VAR_NAME patterns (word boundary)
                config_dict[key] = re.sub(r'\$(\w+)', replace_env_var, config_dict[key])

    def _deep_merge(self, base: Dict[str, Any], updates: Dict[str, Any]) -> None:
        """
        Deep merge updates into base dictionary.

        Args:
            base: Base dictionary to merge into
            updates: Updates to merge
        """
        for key, value in updates.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_merge(base[key], value)
            else:
                base[key] = value

    def reload(self) -> T:
        """
        Reload configuration from all sources.

        Returns:
            Updated configuration object
        """
        self._raw_config = None
        self._validated_config = None
        return self.load()

    @property
    def config(self) -> T:
        """
        Get the current configuration, loading it if necessary.

        Returns:
            Current configuration object
        """
        if self._validated_config is None:
            self.load()
        return self._validated_config

    def update_from_dict(self, updates: Dict[str, Any]) -> T:
        """
        Update configuration with values from a dictionary.

        Args:
            updates: Dictionary with configuration updates

        Returns:
            Updated configuration object
        """
        if self._raw_config is None:
            self.load()

        update_config = config_from_dict(updates)
        self._raw_config = self._raw_config + update_config

        config_dict = self._to_dict(self._raw_config)
        self._validated_config = self.config_class(**config_dict)

        return self._validated_config

    def get_nested(self, path: str, default: Any = None) -> Any:
        """
        Get a nested configuration value using dot notation.

        Args:
            path: Dot-separated path to the configuration value
            default: Default value if path doesn't exist

        Returns:
            Configuration value or default
        """
        if self._validated_config is None:
            self.load()

        current = self._validated_config
        for part in path.split('.'):
            if hasattr(current, part):
                current = getattr(current, part)
            else:
                return default
        return current

    def to_dict(self) -> Dict[str, Any]:
        """
        Export current configuration as a dictionary.

        Returns:
            Dictionary representation of configuration
        """
        if self._validated_config is None:
            self.load()
        return self._validated_config.model_dump()

    def to_json(self, exclude_none: bool = True, exclude_defaults: bool = False) -> str:
        """
        Export current configuration as JSON string.

        Args:
            exclude_none: Exclude None values
            exclude_defaults: Exclude default values

        Returns:
            JSON string representation
        """
        if self._validated_config is None:
            self.load()
        return self._validated_config.model_dump_json(
            exclude_none=exclude_none,
            exclude_defaults=exclude_defaults,
            indent=2
        )


# Global configuration instance
_config_manager: Optional[ConfigManager] = None


@lru_cache(maxsize=1)
def get_config_manager() -> ConfigManager:
    """
    Get the global configuration manager instance.

    Returns:
        ConfigManager instance
    """
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager


def get_config() -> AppConfig:
    """
    Get the current application configuration.

    Returns:
        AppConfig instance
    """
    return get_config_manager().config


def reload_config() -> AppConfig:
    """
    Reload configuration from all sources.

    Returns:
        Updated AppConfig instance
    """
    return get_config_manager().reload()


# Example usage and helper functions
def create_default_config_file(path: str = "./config.json"):
    """
    Create a default configuration file with example values.

    Args:
        path: Path where to create the config file
    """
    import json

    default_config = {
        "app_name": "Minerva",
        "environment": "development",
        "debug": False,
        "vector_store": {
            "provider": "chromadb",
            "collection_name": "arxiv_papers"
        },
        "llm": {
            "client": {
                "provider": "openai",
                "api_key": None,
                "timeout": 60.0,
                "max_retries": 3
            },
            "completion": {
                "model": "gpt-4o-mini",
                "temperature": 0.7,
                "max_tokens": None
            },
            "embedding": {
                "model": "text-embedding-ada-002",
                "batch_size": 100
            }
        },
        "api": {
            "host": "0.0.0.0",
            "port": 8000
        },
        "logging": {
            "level": "INFO"
        }
    }

    with open(path, 'w') as f:
        json.dump(default_config, f, indent=2)

    print(f"Default configuration file created at: {path}")


# Export configuration classes for external use
__all__ = [
    "AppConfig",
    "VectorStoreConfig",
    "GraphStoreConfig",
    "TextChunkingConfig",
    "LLMConfig",
    "LLMClientConfig",
    "CompletionConfig",
    "EmbeddingConfig",
    "StructuredOutputConfig",
    "LLMProvider",
    "ProcessingConfig",
    "APIConfig",
    "LoggingConfig",
    "ToolsConfig",
    "SearxConfig",
    "ArxivConfig",
    "ConfigManager",
    "get_config",
    "get_config_manager",
    "reload_config",
    "create_default_config_file"
]

