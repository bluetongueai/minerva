# CLAUDE.md - Chat Module Documentation

This document provides guidance for working with the chat module in the Minerva.

## Module Overview

The chat module implements stateless conversational RAG (Retrieval-Augmented Generation) functionality, enabling interactive Q&A sessions with indexed academic papers. It bridges the vector store, LLM clients, and API endpoints to provide context-aware conversational experiences. The system is completely stateless - conversation history must be provided by the client with each request.

## Architecture

### Core Components

#### 1. ConversationService (`service.py`)
The main service orchestrating conversational RAG operations:
- **Purpose**: Handles chat interactions with the document index
- **Key Responsibilities**:
  - Context retrieval from ChromaDB
  - Token-budgeted context window construction
  - LLM message preparation with retrieved context
  - Response streaming support
  - Source document tracking

#### 2. ContextBuilder (`context.py`)
Intelligent context window management:
- **Purpose**: Manages token budgets and formats context for different use cases
- **Key Capabilities**:
  - Token counting using tiktoken
  - Multi-strategy context building (general, Q&A, conversational)
  - Document truncation to fit token limits
  - Text chunking by token count

#### 3. Prompt (`prompt.py`)
Simple prompt template loader and formatter:
- **Purpose**: Load and format prompt templates from files
- **Key Methods**:
  - `load(file_path)`: Load prompt template from file
  - `format(**kwargs)`: Format template with variables using Python string formatting
- **Usage**:
  ```python
  from src.chat.prompt import Prompt

  # Load prompt from file
  prompt = Prompt.load("prompts/analysis.txt")

  # Format with variables
  formatted = prompt.format(
      paper_content=paper.content,
      task="extract key concepts"
  )
  ```
- **Note**: Used primarily by AnalyzeStage for LLM prompt formatting

#### 4. Data Models (`models.py`)
Pydantic models defining the conversation interface:
- **ConversationMessage**: Individual message with role and content
- **ConversationRequest**: Chat request with complete conversation history and parameters (stateless - client must send full history)
- **SourceDocument**: Retrieved document reference with relevance score
- **ConversationResponse**: Complete response with sources and token stats
- **StreamingConversationChunk**: Incremental response for streaming

## Data Flow

```
User Query → ConversationService
    ↓
1. Extract last user message for retrieval
2. Search ChromaDB for relevant documents
3. Build token-budgeted context window
4. Prepare system prompt with context
5. Send to LLM with conversation history
6. Return response with sources
```

## Key Features

### Stateless Architecture
The conversation system is completely stateless:
- No server-side conversation persistence
- Client must send complete conversation history with each request
- Each request is independent - no session tracking
- Simplifies scaling and deployment

### Tool-Based Agent System (NEW)
The chat system now supports agentic workflows with tool calling:
- **Tool Registry Integration**: Automatic tool discovery from `src/tools/` module
- **Agent Loop**: Iterative tool execution until task completion or max iterations
- **Available Tools**: SearchTool, GetDocumentTool, ListDocumentsTool, MetadataSearchTool, UpdateDocumentTool
- **Configurable**: Enable/disable via `config.tools.enabled` (default: disabled)
- **Max Iterations**: Configurable safety limit (default: 10, max: 20)
- **Tool Execution**: Each tool call is validated, executed, and results fed back to the LLM
- **Error Handling**: Failed tool calls return structured error responses

**How It Works**:
1. When tools are enabled, tool schemas are injected into LLM completion requests
2. If LLM responds with tool calls, the agent loop executes them via ToolRegistry
3. Tool results are appended as "tool" role messages
4. LLM is called again with updated conversation including tool results
5. Loop continues until LLM provides final answer or max iterations reached

**Configuration**:
```python
config.tools.enabled = True  # Enable tool usage
config.tools.max_iterations = 10  # Max agent loop iterations
config.tools.parallel_execution = False  # Future: parallel tool execution
```

### 1. Multi-Mode Chat Operations

#### Index-Wide Chat (`chat_with_index`)
- Searches entire document collection
- Supports metadata filtering for scoped queries
- Returns relevant sources with relevance scores

#### Paper-Specific Chat (`chat_with_paper`)
- Filters context to single ArXiv paper
- Maintains conversation context within paper scope
- Ideal for deep-dive paper analysis

#### Streaming Support (`chat_with_streaming`)
- Async generator for real-time responses
- Incremental token delivery
- Sources and stats in final chunk

### 2. Context Management

#### Token Budget Control
- Configurable max context tokens (default 3000)
- Dynamic document inclusion based on token limits
- Model-specific tokenizer selection

#### Source Attribution
- Automatic source numbering in prompts
- Source metadata preservation
- Relevance score tracking

### 3. Flexible Configuration

#### Request Parameters
- `max_context_documents`: Number of documents to retrieve (1-20)
- `max_context_tokens`: Token budget for context (100-10000)
- `temperature`: LLM creativity control (0.0-2.0)
- `model`: Override default LLM model
- `include_sources`: Toggle source inclusion in response
- `stream`: Enable streaming responses

## Integration Points

### Dependencies
```python
# Storage layer
- ChromaDBStore: Vector retrieval
- DocumentEmbedder: Query embedding

# LLM layer
- LLMClient: Model interactions
- Message: LLM message format (now supports tool_calls and tool_call_id)
- CompletionConfig: Generation parameters (now supports tools and tool_choice)
- ToolCall: Tool call representation

# Tools layer (NEW)
- ToolRegistry: Central tool management
- Tool: Base class for all tools
- Available tools: SearchTool, GetDocumentTool, ListDocumentsTool, MetadataSearchTool, UpdateDocumentTool

# Configuration
- AppConfig: Global settings
- CompletionConfig: Model-specific config
- ToolsConfig: Tool system configuration (enabled, max_iterations, parallel_execution)
```

### API Endpoints
```python
# Conversational endpoint (stateless)
POST /api/chat  # Chat with indexed documents (client sends full history)
```

## Implementation Patterns

### 1. Service Initialization
```python
service = ConversationService(
    store=chromadb_store,
    llm_client=llm_client,
    embedder=embedder,
    config=app_config
)
```

### 2. Basic Chat Flow
```python
# Prepare request
request = ConversationRequest(
    messages=[
        ConversationMessage(role=ConversationRole.USER, content="Question?")
    ],
    max_context_documents=5,
    max_context_tokens=3000
)

# Execute chat
response, sources, stats = await service.chat_with_index(request)
```

### 3. Streaming Implementation
```python
async for chunk in service.chat_with_streaming(request):
    if chunk["finished"]:
        # Process sources and stats
        pass
    else:
        # Stream delta to client
        yield chunk["delta"]
```

## Token Management Strategy

### Token Allocation
1. **Reserve tokens** for question/history
2. **Calculate available** for context
3. **Iteratively add** documents until budget exhausted
4. **Truncate last** document if partially fits

### Model-Specific Handling
- Attempts model-specific tokenizer via tiktoken
- Falls back to cl100k_base encoding
- Provides quick estimation (4 chars ≈ 1 token)

## Error Handling

### Common Scenarios
1. **No user messages**: Raises ValueError
2. **Token overflow**: Gracefully truncates context
3. **Missing tokenizer**: Falls back to default
4. **Empty retrieval**: Returns with empty context

## Performance Considerations

### Optimization Points
1. **Batch retrieval**: Single vector search per request
2. **Token pre-calculation**: Avoids redundant encoding
3. **Streaming support**: Reduces time-to-first-token
4. **Context caching**: Potential for conversation-level cache

### Scalability Factors
- Document retrieval count (configurable)
- Context window size (token-limited)
- Conversation history depth (managed in prompts)
- Concurrent request handling (async-ready)

## Agent Loop Implementation Details

### Tool Execution Flow
```python
1. LLM Response with Tool Calls:
   {
     "tool_calls": [
       {
         "id": "call_abc123",
         "type": "function",
         "function": {
           "name": "search_documents",
           "arguments": '{"query": "transformers", "n_results": 5}'
         }
       }
     ]
   }

2. Tool Execution:
   - Parse tool arguments (JSON string → dict)
   - Execute via ToolRegistry.execute_tool()
   - Handle success/error with structured response

3. Tool Result Message:
   {
     "role": "tool",
     "content": '{"results": [...]}',
     "tool_call_id": "call_abc123",
     "name": "search_documents"
   }

4. Continue Loop:
   - Append tool results to conversation
   - Call LLM again with updated history
   - Repeat until no more tool calls
```

### Safety & Performance
- **Max Iterations**: Prevents infinite loops (configurable, default 10)
- **Token Tracking**: Accumulates token usage across all iterations
- **Error Recovery**: Failed tools return error JSON, loop continues
- **Logging**: Detailed logging at each step for debugging

## Future Enhancements

### Potential Improvements
1. **Semantic caching**: Cache similar query results
2. **Hybrid search**: Combine vector + keyword retrieval
3. **Citation formatting**: Enhanced source referencing
4. **Optional conversation persistence**: Add optional server-side history storage
5. **Session management**: Optional session tracking for stateful mode
6. **Parallel tool execution**: Execute multiple independent tool calls simultaneously (config.tools.parallel_execution)
7. **Tool usage analytics**: Track which tools are most useful
8. **Dynamic tool selection**: LLM-driven tool filtering based on query

### Extension Points
- Custom prompt templates
- Alternative context strategies
- Specialized paper analysis modes
- Multi-modal content support
- Custom tool implementations

## Testing Approach

### Unit Tests
- Mock ChromaDB responses
- Token counting verification
- Context building with limits
- Message formatting

### Integration Tests
- End-to-end chat flow
- Streaming response validation
- Multi-turn conversations
- Error scenario handling

## Security Considerations

1. **Input sanitization**: Clean user messages
2. **Token limits**: Prevent resource exhaustion
3. **Rate limiting**: Control request frequency
4. **Content filtering**: Optional safety checks
5. **Source validation**: Verify document authenticity

## Usage Examples

### Basic Q&A
```python
# Simple question about indexed papers
messages = [
    ConversationMessage(
        role=ConversationRole.USER,
        content="What are the latest advances in transformer architectures?"
    )
]
```

### Paper Analysis
```python
# Deep dive into specific paper
response = await service.chat_with_paper(
    arxiv_id="2017.03543",  # Attention is All You Need
    request=ConversationRequest(messages=messages)
)
```

### Filtered Research
```python
# Query specific categories
metadata_filter = {"categories": ["cs.CL", "cs.AI"]}
response = await service.chat_with_index(
    request=request,
    metadata_filter=metadata_filter
)
```

## Monitoring & Logging

### Key Metrics
- Token usage per request
- Context retrieval latency
- LLM response time
- Source relevance distribution
- Conversation length statistics

### Debug Points
- Query text (truncated for privacy)
- Retrieved document count
- Context token usage
- Total conversation tokens
