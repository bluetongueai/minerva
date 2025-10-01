# CLAUDE.md - LLM Clients Module

This document provides guidance for Claude Code and other AI agents when working with the LLM clients module in this repository.

## Module Overview

The `src/clients` module provides a unified interface for interacting with multiple Large Language Model (LLM) providers. It abstracts the complexity of different provider APIs through a common interface, leveraging LiteLLM for broad compatibility.

**Module Exports** (`__init__.py`):
- `BaseLLMClient`: Base implementation using LiteLLM
- `LLMClientFactory`: Factory for creating provider-specific clients
- `OpenAIClient`: OpenAI-specific client
- `AnthropicClient`: Anthropic-specific client
- `LocalLLMClient`: Client for local inference servers

## Architecture

### Core Components

#### 1. BaseLLMClient (`base_client.py`)
The foundation class that implements the common LLM client interface using LiteLLM.

**Key Responsibilities:**
- LiteLLM configuration and setup
- Model name preparation for different providers
- Message format conversion
- Completion request handling (standard and structured)
- Embedding generation with batching
- Health checks
- Comprehensive logging at multiple levels (INFO, DEBUG, TRACE)

**Core Methods:**
- `complete()`: Standard text completion with optional tool calling support
- `complete_structured()`: JSON schema-constrained outputs with validation and automatic retry
- `embed()`: Text embedding generation with automatic batching
- `health_check()`: Provider connectivity verification (skips for providers without hardcoded models)
- `get_provider()`: Returns the configured LLMProvider
- `get_supported_models()`: List of supported models per provider

**Tool Calling Support:**
- Extracts `tool_calls` from completion responses when present
- Returns structured tool call data with `id`, `type`, and `function` details
- Compatible with function calling APIs (OpenAI, Anthropic, etc.)

**Supported Models (in BaseLLMClient):**
- Returns hardcoded model lists for major providers (OpenAI, Anthropic, Google, Cohere, Mistral, Groq, DeepSeek)
- Returns empty list for local providers (Ollama, LMStudio, LlamaCpp, OpenAI Compatible) - use LocalLLMClient's `list_available_models()` instead
- Provider-specific clients may override with extended model lists

#### 2. LLMClientFactory (`factory.py`)
Factory pattern implementation for creating appropriate client instances.

**Key Features:**
- Automatic provider detection from API URLs
- Environment variable configuration with fallback to generic `LLM_API_KEY`
- Client registry for extensibility (use `register_client()` to add new providers)
- Smart configuration building with precedence rules
- Automatic `api_base` vs `api_url` routing based on provider type

**Provider Detection Logic:**
- Analyzes API URL patterns to identify providers via hostname matching
- Checks for provider-specific hostnames (e.g., `api.openai.com`, `api.anthropic.com`)
- Defaults to OPENAI_COMPATIBLE for unknown endpoints
- Special handling for localhost/127.0.0.1/0.0.0.0:
  - Port 11434 or path contains "ollama" → OLLAMA
  - Port 1234 → LMSTUDIO
  - Port 8080 → LLAMACPP
  - Other ports → OPENAI_COMPATIBLE

#### 3. Provider-Specific Clients

**OpenAIClient** (`openai_client.py`)
- Direct OpenAI API support
- Extended model list including GPT-4o variants (latest: `gpt-4o-2024-11-20`), GPT-4 Turbo, GPT-3.5, and embedding models (`text-embedding-3-small`, `text-embedding-3-large`, `text-embedding-ada-002`)
- No model name transformation needed
- Includes 22 supported models across chat and embedding

**AnthropicClient** (`anthropic_client.py`)
- Claude model family support
- Latest models: `claude-3-5-sonnet-20241022`, `claude-3-5-haiku-20241022`
- Includes Claude 3 Opus, Sonnet, Haiku, and legacy Claude 2.x models
- Direct model name passthrough (no transformation)
- Includes 8 supported models total

**LocalLLMClient** (`local_client.py`)
- Supports local inference servers (Ollama, LMStudio, LlamaCpp, OpenAI Compatible)
- Dynamic model discovery for Ollama via `/api/tags` endpoint
- Automatic default API base configuration:
  - Ollama: `http://localhost:11434`
  - LMStudio: `http://localhost:1234/v1`
  - LlamaCpp: `http://localhost:8080/v1`
- Async `list_available_models()` method for runtime model discovery
- Includes 14+ predefined Ollama models (llama3.x, qwen2.5, gemma2, mistral, mixtral, codellama, deepseek-coder-v2, embeddings)

### Type System

The module uses types from multiple locations:
- `src/config.py`: Configuration classes (LLMClientConfig, CompletionConfig, EmbeddingConfig, StructuredOutputConfig, LLMProvider)
- `src/types/llm/message.py`: Message class for conversation
- `src/types/llm/completion_response.py`: CompletionResponse for text generation results
- `src/types/llm/embedding_response.py`: EmbeddingResponse for embedding results
- `src/types/llm/client.py`: LLMClient abstract base class

## Provider Support Matrix

| Provider | Client Class | Model Name Prefix | Environment Variable |
|----------|-------------|-------------------|---------------------|
| OpenAI | OpenAIClient | None | OPENAI_API_KEY |
| Anthropic | AnthropicClient | None | ANTHROPIC_API_KEY |
| Google | BaseLLMClient | None | GOOGLE_API_KEY |
| Cohere | BaseLLMClient | None | COHERE_API_KEY |
| Azure | BaseLLMClient | azure/ | AZURE_API_KEY, AZURE_API_VERSION |
| Bedrock | BaseLLMClient | bedrock/ | AWS_DEFAULT_REGION |
| Vertex | BaseLLMClient | vertex_ai/ | GCP_PROJECT_ID, GCP_REGION |
| Groq | BaseLLMClient | None | GROQ_API_KEY |
| DeepSeek | BaseLLMClient | None | DEEPSEEK_API_KEY |
| Mistral | BaseLLMClient | None | MISTRAL_API_KEY |
| Together | BaseLLMClient | None | TOGETHER_API_KEY |
| Replicate | BaseLLMClient | None | REPLICATE_API_TOKEN |
| HuggingFace | BaseLLMClient | huggingface/ | HUGGINGFACE_API_KEY |
| Ollama | LocalLLMClient | ollama/ | None (local) |
| LMStudio | LocalLLMClient | openai/ | None (local) |
| LlamaCpp | LocalLLMClient | openai/ | None (local) |
| OpenAI Compatible | LocalLLMClient | openai/ | None |

## Usage Patterns

### Basic Client Creation

```python
from src.clients import LLMClientFactory
from src.config import LLMProvider, LLMClientConfig

# Auto-detect provider from URL
client = LLMClientFactory.create_client(api_url="https://api.openai.com/v1")

# Explicit provider specification
client = LLMClientFactory.create_client(provider=LLMProvider.ANTHROPIC)

# Full configuration
config = LLMClientConfig(
    provider=LLMProvider.OPENAI,
    api_key="sk-...",
    timeout=30.0,
    max_retries=5
)
client = LLMClientFactory.create_client(config=config)
```

### Text Completion

```python
from src.types.llm.message import Message
from src.config import CompletionConfig

messages = [
    Message(role="system", content="You are a helpful assistant"),
    Message(role="user", content="What is the capital of France?")
]

config = CompletionConfig(
    model="gpt-4o-mini",
    temperature=0.7,
    max_tokens=100
)

response = await client.complete(messages, config)
print(response.content)  # Text response
print(response.usage)    # Token usage dict: {"prompt_tokens", "completion_tokens", "total_tokens"}
print(response.tool_calls)  # Tool calls if present, otherwise None
```

### Structured Output

```python
from pydantic import BaseModel
from src.config import StructuredOutputConfig

class CityInfo(BaseModel):
    name: str
    country: str
    population: int

output_config = StructuredOutputConfig(
    schema_model=CityInfo,
    strict=True,
    max_retries=3
)

result = await client.complete_structured(messages, output_config, config)
# result is a validated CityInfo instance
```

### Embedding Generation

```python
from src.config import EmbeddingConfig

embedding_config = EmbeddingConfig(
    model="text-embedding-ada-002",
    batch_size=100
)

# Single text
response = await client.embed("Hello world", embedding_config)

# Batch processing (automatic batching)
texts = ["Text 1", "Text 2", "Text 3"]
response = await client.embed(texts, embedding_config)
embeddings = response.embeddings  # List of embedding vectors
```

### Local Model Discovery (LocalLLMClient only)

```python
from src.clients import LocalLLMClient
from src.config import LLMClientConfig, LLMProvider

# Create Ollama client
config = LLMClientConfig(provider=LLMProvider.OLLAMA)
client = LocalLLMClient(config)

# Get predefined models
supported = client.get_supported_models()  # Returns hardcoded list

# Dynamically discover available models (queries Ollama API)
available = await client.list_available_models()  # Returns actual installed models
```

## Configuration Precedence

1. Explicit configuration parameters (highest)
2. Environment variables
3. Default values (lowest)

### Environment Variables

- Generic: `LLM_API_KEY`, `LLM_API_URL`
- Provider-specific: `{PROVIDER}_API_KEY` (e.g., `OPENAI_API_KEY`)
- Azure: `AZURE_API_KEY`, `AZURE_API_VERSION`
- AWS Bedrock: `AWS_DEFAULT_REGION`
- GCP Vertex: `GCP_PROJECT_ID`, `GCP_REGION`

## Logging Levels

The module uses comprehensive logging with three levels:
- **INFO**: High-level operations (client init, request completion)
- **DEBUG**: Detailed operation info (config details, token usage)
- **TRACE**: Fine-grained debugging (parameter preparation, response parsing)

## Error Handling

All client methods have comprehensive error handling:

**Completion Errors:**
- API errors are propagated with detailed logging (error type, provider, model)
- Logs at ERROR level with exception details
- No automatic retry (configure via `max_retries` in LLMClientConfig for connection-level retries)

**Structured Output Errors:**
- `JSONDecodeError`: Automatic retry up to `max_retries` (default: 3)
- `ValidationError`: Automatic retry with error feedback to LLM
- Retries include system message with validation error details
- Final attempt failure raises the exception

**Embedding Errors:**
- Batch processing failures are logged with batch number and error type
- Full exception propagated after logging

**Health Check Errors:**
- Returns `False` on failure, does not raise exceptions
- Logs error details at ERROR level
- Skips check for providers without hardcoded models (returns `True`)

**Logging Pattern:**
- INFO: High-level operation status
- ERROR: Failures with exception details
- DEBUG: Error context (type, provider)
- TRACE: Detailed debugging info

## Extension Points

### Adding New Providers

1. Create a new client class extending `BaseLLMClient`
2. Override methods if provider needs special handling
3. Register with factory:

```python
from src.clients import LLMClientFactory
from src.config import LLMProvider

LLMClientFactory.register_client(
    LLMProvider.NEW_PROVIDER,
    NewProviderClient
)
```

### Custom Model Name Mapping

Override `_prepare_model_name()` in your client class:

```python
def _prepare_model_name(self, model: str) -> str:
    # Custom transformation logic
    return f"custom/{model}"
```

## Known Issues and Limitations

1. **Local Providers**: Require manual API base configuration or rely on default ports (automatically configured if not specified)
2. **Embedding Batching**: Automatic batching may impact latency for small request volumes
3. **Model Discovery**: Dynamic model listing only implemented for Ollama provider via `list_available_models()`
4. **Health Checks**: Automatically skipped for providers without hardcoded model lists (Ollama, LMStudio, etc.) - they return `True` by default
5. **Structured Output**: Uses JSON schema mode with automatic retry on validation failures (max retries configurable)

## Best Practices

1. **Always use the factory** for client creation to ensure proper configuration
2. **Set appropriate timeouts** for long-running operations (default: 30s)
3. **Use structured outputs** when you need validated, typed responses (automatic retry on validation failures)
4. **Configure batch sizes** for embeddings based on your use case (default: 100)
5. **Enable debug logging** for troubleshooting provider issues (INFO, DEBUG, TRACE levels available)
6. **Implement health checks** before critical operations (note: skipped for local providers without models)
7. **Handle provider-specific errors** gracefully with fallback strategies
8. **For Ollama**: Use `list_available_models()` to discover installed models dynamically
9. **Tool calling**: Check `response.tool_calls` after completion to handle function calls
10. **Token tracking**: Use `response.usage` to monitor token consumption across requests

## Important Implementation Details

1. **LiteLLM Configuration**: Set globally on client initialization (verbose=False, drop_params=True)
2. **Model Name Transformation**: Applied automatically based on provider (e.g., `ollama/`, `azure/`, `openai/` prefixes)
3. **Embedding Response Handling**: Supports both dict and object responses from LiteLLM for compatibility
4. **Custom Headers**: Passed via `extra_headers` parameter when provided in config
5. **API Base vs API URL**: Local providers use `api_base`, cloud providers may use `api_url`
6. **Message Conversion**: Messages converted to dicts using `model_dump(exclude_none=True)`
7. **Token Usage Tracking**: Accumulated across batches for embedding operations
8. **Structured Output Retry**: Adds system message with validation error to conversation on retry

## Testing Considerations

When writing tests for code using these clients:
1. Mock at the client level, not the LiteLLM level
2. Use `config.provider` to verify correct provider selection
3. Test batch processing edge cases for embeddings
4. Verify structured output validation and retry logic
5. Ensure environment variable precedence is respected
6. Test tool call extraction from completion responses
7. Verify automatic retry behavior for structured outputs (JSON/validation errors)
