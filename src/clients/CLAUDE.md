# CLAUDE.md - LLM Clients Module

This document provides guidance for Claude Code and other AI agents when working with the LLM clients module in this repository.

## Module Overview

The `src/clients` module provides a unified interface for interacting with multiple Large Language Model (LLM) providers. It abstracts the complexity of different provider APIs through a common interface, leveraging LiteLLM for broad compatibility.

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
- `complete()`: Standard text completion
- `complete_structured()`: JSON schema-constrained outputs with validation
- `embed()`: Text embedding generation with automatic batching
- `health_check()`: Provider connectivity verification
- `get_supported_models()`: List of supported models per provider

#### 2. LLMClientFactory (`factory.py`)
Factory pattern implementation for creating appropriate client instances.

**Key Features:**
- Automatic provider detection from API URLs
- Environment variable configuration
- Client registry for extensibility
- Smart configuration building with precedence rules

**Provider Detection Logic:**
- Analyzes API URL patterns to identify providers
- Defaults to OPENAI_COMPATIBLE for unknown endpoints
- Special port detection for local providers (Ollama: 11434, LMStudio: 1234, LlamaCpp: 8080)

#### 3. Provider-Specific Clients

**OpenAIClient** (`openai_client.py`)
- Direct OpenAI API support
- Extended model list including GPT-4o, GPT-3.5, and embedding models
- No model name transformation needed

**AnthropicClient** (`anthropic_client.py`)
- Claude model family support
- Includes latest Sonnet, Haiku, and Opus variants
- Direct model name passthrough

**LocalLLMClient** (`local_client.py`)
- Supports local inference servers (Ollama, LMStudio, LlamaCpp)
- Dynamic model discovery for Ollama
- Configurable API base URLs with sensible defaults
- Async model listing capability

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
    model="gpt-3.5-turbo",
    temperature=0.7,
    max_tokens=100
)

response = await client.complete(messages, config)
print(response.content)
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

- All clients raise exceptions for API errors
- Structured output includes automatic retry logic for validation failures
- Health checks return boolean status without raising exceptions
- Detailed error logging includes error type and provider context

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

1. **Local Providers**: Require manual API base configuration or rely on default ports
2. **Embedding Batching**: Automatic batching may impact latency for small request volumes
3. **Model Discovery**: Dynamic model listing only implemented for Ollama provider

## Best Practices

1. **Always use the factory** for client creation to ensure proper configuration
2. **Set appropriate timeouts** for long-running operations
3. **Use structured outputs** when you need validated, typed responses
4. **Configure batch sizes** for embeddings based on your use case
5. **Enable debug logging** for troubleshooting provider issues
6. **Implement health checks** before critical operations
7. **Handle provider-specific errors** gracefully with fallback strategies

## Testing Considerations

When writing tests for code using these clients:
1. Mock at the client level, not the LiteLLM level
2. Use `config.provider` to verify correct provider selection
3. Test batch processing edge cases for embeddings
4. Verify structured output validation and retry logic
5. Ensure environment variable precedence is respected