# CLAUDE.md - Chat Module Documentation

This document provides guidance for working with the chat module in the Minerva project.

## Module Overview

The chat module (`src/chat/`) implements stateless conversational RAG (Retrieval-Augmented Generation) functionality, enabling interactive Q&A sessions with indexed academic papers. It bridges the vector store, knowledge graph, LLM clients, and API endpoints to provide context-aware conversational experiences with optional agentic tool execution.

**Key Characteristics**:
- **Stateless Architecture**: No server-side conversation persistence - client manages full history
- **Hybrid Search Integration**: Automatic query classification and vector+graph fusion for context retrieval
- **Agent Loop Support**: Optional iterative tool execution with 12 available tools
- **Focus Document Awareness**: Boost relevance for specific papers in conversations
- **Token-Budgeted Context**: Intelligent context window management with configurable limits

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
  prompt = Prompt.load("src/prompts/base_prompt.txt")

  # Format with variables
  formatted = prompt.format(
      context=context_string
  )
  ```
- **Implementation**: Simple dataclass wrapper around string templates
- **Note**: Used by ConversationService for system prompt formatting and by AnalyzeStage for LLM prompt formatting

#### 4. Data Models (`models.py`)
Pydantic models defining the conversation interface:
- **ConversationRole**: Enum with SYSTEM, USER, ASSISTANT roles
- **ConversationMessage**: Individual message with role, content, and optional timestamp
- **ConversationRequest**: Chat request with complete conversation history and parameters (stateless - client must send full history)
  - Includes `focus_document_id` for boosting relevance of specific document chunks
- **FilteredConversationRequest**: Extends ConversationRequest with metadata filters
- **PaperConversationRequest**: Extends ConversationRequest with ArXiv ID for paper-specific chat
- **SourceDocument**: Retrieved document reference with relevance score and metadata
- **ConversationResponse**: Complete response with sources, model info, and token stats
- **StreamingConversationChunk**: Incremental response for streaming with delta and finished flag

## Data Flow

```
User Query → ConversationService
    ↓
1. Extract last user message for retrieval
2. Hybrid Search (HybridSearchService): Fuse vector + graph results with auto query classification
3. Optional focus document boost (1.3x multiplier for chunks from specific paper)
4. Build token-budgeted context window with source metadata
5. Prepare system prompt with context (+ focus document info if applicable)
6. Add conversation history to messages
7. If tools enabled: Run agent loop with tool execution
8. Else: Standard LLM completion
9. Return response with sources and token stats
```

## Key Features

### Stateless Architecture
The conversation system is completely stateless:
- No server-side conversation persistence
- Client must send complete conversation history with each request
- Each request is independent - no session tracking
- Simplifies scaling and deployment

### Tool-Based Agent System
The chat system supports agentic workflows with tool calling:
- **Tool Registry Integration**: Automatic tool discovery from `src/tools/` module
- **Agent Loop**: Iterative tool execution until task completion or max iterations
- **Available Tools** (12 total):
  - **Vector Store Tools** (5): SearchTool, GetDocumentTool, ListDocumentsTool, MetadataSearchTool, UpdateDocumentTool
  - **Knowledge Graph Tools** (5): GetCitationsTool, GetRelatedPapersTool, FindCitationPathTool, GetConceptPapersTool, GetPapersByAuthorTool
  - **External Tools** (2): FetchPaperTool, WebSearchTool
- **Configurable**: Enable/disable via `config.tools.enabled` (default: **enabled** as of current implementation)
- **Max Iterations**: Configurable safety limit (default: 10 via `config.tools.max_iterations`)
- **Tool Execution**: Each tool call is validated, executed, and results fed back to the LLM
- **Error Handling**: Failed tool calls return structured error responses with JSON format

**How It Works**:
1. When tools are enabled, tool schemas are injected into LLM completion requests
2. If LLM responds with tool calls, the agent loop executes them via ToolRegistry
3. Tool results are appended as "tool" role messages
4. LLM is called again with updated conversation including tool results
5. Loop continues until LLM provides final answer or max iterations reached

**Configuration**:
```python
config.tools.enabled = True  # Enable tool usage (default: True as of current implementation)
config.tools.max_iterations = 10  # Max agent loop iterations (default: 10)
config.tools.parallel_execution = False  # Future: parallel tool execution (not yet implemented)
```

### Hybrid Search Integration
The chat system uses HybridSearchService for intelligent context retrieval:
- **Automatic Query Classification**: Determines if query needs vector, graph, or both
- **Result Fusion**: Combines vector similarity and graph-based retrieval using RRF or weighted fusion
- **Query Expansion**: Optional query expansion for better retrieval (configurable)
- **Source Tracking**: Each retrieved document includes vector rank, graph rank, and fusion source
- **Focus Document Boost**: Optional 1.3x relevance multiplier for chunks from a specific paper

### Focus Document Feature
The `focus_document_id` parameter enables paper-aware conversations:
- **Auto Context Boost**: Chunks from focus document get 1.3x relevance score
- **System Prompt Enhancement**: LLM is informed about the currently viewed paper
- **Implicit Reference Handling**: "this paper" refers to focus document
- **Tool Suggestion**: System prompt suggests using `get_document` tool for full content

### 1. Multi-Mode Chat Operations

#### Index-Wide Chat (`chat_with_index`)
- Searches entire document collection using hybrid search
- Supports metadata filtering for scoped queries
- Supports focus document for paper-aware conversations
- Returns relevant sources with relevance scores and fusion metadata
- Enables agent loop with tool execution when tools are enabled

#### Paper-Specific Chat (`chat_with_paper`)
- Filters context to single ArXiv paper via metadata filter
- Delegates to `chat_with_index` with `arxiv_id` filter
- Ideal for deep-dive paper analysis

#### Streaming Support (`chat_with_streaming`)
- Async generator for real-time responses
- Incremental token delivery via deltas
- Sources and stats in final chunk
- **Note**: Streaming does not support tool execution (tools require complete responses)

### 2. Context Management

#### Token Budget Control
- Configurable max context tokens (default 3000, range: 100-10000)
- Dynamic document inclusion based on token limits
- Model-specific tokenizer selection via tiktoken
- Falls back to cl100k_base encoding if model not found

#### Source Attribution
- Automatic source numbering in prompts (e.g., "[Source 1]")
- Includes Document ID and Parent Paper ID for tool calling
- Preserves full metadata (title, arxiv_id, references, etc.)
- Includes reference lists when available
- Tracks vector rank, graph rank, and fusion source
- Relevance score tracking with optional focus boost

### 3. Flexible Configuration

#### Request Parameters
- `messages`: List of ConversationMessage (required - full history for stateless chat)
- `max_context_documents`: Number of documents to retrieve (default: 5, range: 1-20)
- `max_context_tokens`: Token budget for context (default: 3000, range: 100-10000)
- `temperature`: LLM creativity control (default: 0.7, range: 0.0-2.0)
- `model`: Override default LLM model (optional)
- `include_sources`: Toggle source inclusion in response (default: True)
- `stream`: Enable streaming responses (default: False)
- `focus_document_id`: Document ID to boost in search results (optional, applies 1.3x multiplier)

## Integration Points

### Dependencies
```python
# Storage layer
- ChromaDBStore: Vector database access
- DocumentEmbedder: Query embedding for retrieval
- PDFStorage: PDF file storage (for FetchPaperTool)
- ArangoDBGraphStore: Knowledge graph access (optional, for graph tools)

# Search layer
- HybridSearchService: Unified vector + graph search with fusion

# LLM layer
- LLMClient: Model interactions and completions
- Message: LLM message format (supports tool_calls and tool_call_id)
- CompletionConfig: Generation parameters (supports tools and tool_choice)
- ToolCall: Tool call representation for agent loop

# Tools layer
- ToolRegistry: Central tool management and execution
- Tool: Base class for all tools
- 12 available tools across vector store, knowledge graph, and external categories

# Pipeline layer
- Pipeline: For FetchPaperTool document processing

# Configuration
- AppConfig: Global settings
- CompletionConfig: Model-specific config
- ToolsConfig: Tool system configuration (enabled, max_iterations, parallel_execution)
- HybridSearchConfig: Fusion method, weights, query expansion settings
```

### API Endpoints
The chat service powers these API endpoints:
```python
POST /api/chat/                    # Chat with entire index (stateless)
POST /api/chat/filtered            # Chat with metadata-filtered documents
POST /api/chat/paper/{arxiv_id}    # Chat about specific paper

# All endpoints:
# - Accept ConversationRequest with full message history
# - Return ConversationResponse with response text, sources, and token stats
# - Support optional focus_document_id for paper-aware conversations
# - Enable tool execution when config.tools.enabled = True
```

## Implementation Patterns

### 1. Service Initialization
```python
service = ConversationService(
    store=chromadb_store,
    llm_client=llm_client,
    embedder=embedder,
    config=app_config,
    graph_store=graph_store  # Optional, enables graph tools
)

# Service auto-initializes:
# - HybridSearchService (for context retrieval)
# - ContextBuilder (for token management)
# - ToolRegistry (if config.tools.enabled)
# - Base prompt template (from src/prompts/base_prompt.txt)
```

### 2. Basic Chat Flow
```python
# Prepare request with full conversation history (stateless)
request = ConversationRequest(
    messages=[
        ConversationMessage(role=ConversationRole.USER, content="What are transformers?"),
        ConversationMessage(role=ConversationRole.ASSISTANT, content="Transformers are..."),
        ConversationMessage(role=ConversationRole.USER, content="How do they work?")
    ],
    max_context_documents=5,
    max_context_tokens=3000,
    focus_document_id="doc-abc123"  # Optional: boost specific paper
)

# Execute chat (returns tuple)
response_text, sources, token_stats = await service.chat_with_index(request)

# token_stats includes: prompt_tokens, completion_tokens, total_tokens, context_tokens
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

## Internal Implementation Details

### Context Retrieval (`_retrieve_context`)
```python
# Uses HybridSearchService for intelligent retrieval
async def _retrieve_context(
    query: str,
    max_documents: int,
    metadata_filter: Optional[Dict],
    focus_document_id: Optional[str]
) -> List[SourceDocument]:
    # 1. Hybrid search with auto query classification
    hybrid_results = await self.hybrid_search.search(query, n_results, metadata_filter)

    # 2. Convert to SourceDocument with optional focus boost
    for result in hybrid_results:
        relevance_score = result.score
        if focus_document_id and result.document.metadata.get("parent_document_id") == focus_document_id:
            relevance_score *= 1.3  # Boost chunks from focus document

        sources.append(SourceDocument(...))

    # 3. Re-sort by boosted scores
    if focus_document_id:
        sources.sort(key=lambda x: x.relevance_score, reverse=True)
```

### Context Window Building (`_build_context_window`)
```python
# Token-budgeted context construction
def _build_context_window(sources, max_tokens, model) -> str:
    for i, source in enumerate(sources):
        source_text = f"[Source {i+1}]\n"
        source_text += f"Document ID: {source.document_id}\n"

        # Add parent paper ID for chunk tracking
        if source.metadata.get("parent_document_id"):
            source_text += f"Parent Paper ID: {parent_id}\n"

        # Add metadata (title, arxiv_id, references)
        # Add content snippet

        # Check token budget - break if exceeded
        if current_tokens + tokens > max_tokens:
            break
```

### Agent Loop Implementation (`_run_agent_loop`)
```python
async def _run_agent_loop(messages, completion_config, max_iterations):
    iteration = 0
    total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    while iteration < max_iterations:
        # 1. Call LLM with tool schemas
        response = await self.llm_client.complete(messages, completion_config)

        # 2. Check for tool calls
        if response.tool_calls:
            # Add assistant message with tool calls
            assistant_message = Message(role="assistant", content=response.content, tool_calls=...)
            messages.append(assistant_message)

            # 3. Execute tools
            tool_results = await self._execute_tool_calls(response.tool_calls)
            messages.extend(tool_results)  # Append tool messages

            # 4. Continue loop
            continue

        # No tool calls - return final response
        return response.content, total_usage
```

### Tool Execution (`_execute_tool_calls`)
```python
async def _execute_tool_calls(tool_calls) -> List[Message]:
    tool_messages = []

    for tool_call in tool_calls:
        # 1. Parse arguments
        arguments = json.loads(tool_call["function"]["arguments"])

        # 2. Execute via registry
        result = await self.tool_registry.execute_tool(tool_name, **arguments)

        # 3. Format result as JSON
        if result.success:
            content = json.dumps(result.data, default=str)
        else:
            content = json.dumps({"error": result.error})

        # 4. Create tool message
        tool_messages.append(Message(
            role="tool",
            content=content,
            tool_call_id=tool_id,
            name=tool_name
        ))

    return tool_messages
```

### Safety & Performance Notes
- **Max Iterations**: Prevents infinite loops (configurable via `config.tools.max_iterations`, default 10)
- **Token Tracking**: Accumulates token usage across all agent loop iterations
- **Error Recovery**: Failed tools return structured error JSON, agent loop continues
- **Detailed Logging**: Logs tool execution time, results, and agent loop progress
- **Focus Document Boost**: 1.3x multiplier applied to chunks from focus paper
- **Context Logging**: Full context injected into LLM is logged for debugging

## Future Enhancements

### Potential Improvements
1. **Semantic caching**: Cache similar query results for faster responses
2. **Citation formatting**: Enhanced source referencing in responses
3. **Optional conversation persistence**: Add optional server-side history storage
4. **Session management**: Optional session tracking for stateful mode
5. **Parallel tool execution**: Execute multiple independent tool calls simultaneously (config.tools.parallel_execution flag exists but not implemented)
6. **Tool usage analytics**: Track which tools are most useful for different query types
7. **Dynamic tool selection**: LLM-driven tool filtering based on query context
8. **Streaming with tools**: Add streaming support for agent loop (currently tools disable streaming)

### Extension Points
- Custom prompt templates (currently loads from `src/prompts/base_prompt.txt`)
- Alternative context strategies beyond token-budgeted approach
- Specialized paper analysis modes (e.g., methodology focus, results focus)
- Multi-modal content support (figures, equations, tables)
- Custom tool implementations via Tool base class
- Alternative fusion methods in HybridSearchService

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
request = ConversationRequest(messages=messages)
response_text, sources, stats = await service.chat_with_index(request)
```

### Paper Analysis with Focus
```python
# Deep dive into specific paper with focus boost
response_text, sources, stats = await service.chat_with_paper(
    arxiv_id="1706.03762",  # Attention is All You Need
    request=ConversationRequest(
        messages=messages,
        focus_document_id="paper-doc-id"  # Boosts chunks from this paper
    )
)
```

### Filtered Research
```python
# Query specific categories with metadata filter
metadata_filter = {"categories": "cs.CL"}  # NLP papers only
response_text, sources, stats = await service.chat_with_index(
    request=request,
    metadata_filter=metadata_filter
)
```

### Multi-Turn Conversation
```python
# Stateless multi-turn conversation (client manages history)
request = ConversationRequest(
    messages=[
        ConversationMessage(role=ConversationRole.USER, content="What is attention?"),
        ConversationMessage(role=ConversationRole.ASSISTANT, content="Attention is a mechanism..."),
        ConversationMessage(role=ConversationRole.USER, content="How does it differ from RNNs?")
    ]
)
response_text, sources, stats = await service.chat_with_index(request)
```

## Monitoring & Logging

### Key Metrics Logged
- **Token usage**: prompt_tokens, completion_tokens, total_tokens, context_tokens
- **Context retrieval latency**: Hybrid search execution time
- **LLM response time**: Completion time per iteration
- **Tool execution time**: Per-tool timing in agent loop
- **Source relevance distribution**: Scores with vector/graph ranks
- **Agent loop iterations**: Number of tool execution rounds
- **Focus document boost**: When applied and to which chunks

### Debug Logging Points
- Query text for context retrieval
- Full context injected into LLM (logged at INFO level with separators)
- Retrieved document count and sources
- Context token usage and budget
- Tool calls requested by LLM
- Tool execution results (success/failure)
- Agent loop progress (iteration count)
- Total conversation tokens across iterations
