# CLAUDE.md - Tools Module

This file provides guidance to Claude Code when working with the tools module in this repository.

## Module Overview

The tools module provides a framework for creating agent-compatible tools that interact with the ChromaDB vector store. These tools enable LLM agents to perform structured operations on the document repository through a unified interface following the OpenAI function-calling specification.

## Architecture

### Core Components

#### Base Framework (`tool.py`)
- **Tool**: Abstract base class for all tools
  - Automatic parameter extraction from method signatures
  - Built-in parameter validation with type checking
  - JSON schema generation for OpenAI function calling
  - Unified execution interface with error handling
- **ToolResult**: Standardized result wrapper with success/error states
- **ToolParameter**: Parameter definition with validation constraints
- **ToolParameterType**: Enum for supported parameter types (string, integer, number, boolean, array, object)

#### Tool Registry (`tool_registry.py`)
- Central registry for tool management
- Automatic tool initialization on startup
- Tool discovery and registration
- Unified execution interface
- Schema generation for all registered tools
- Dynamic tool addition/removal support

### Available Tools

#### Vector Store Tools

##### SearchTool (`search_tool.py`)
- **Purpose**: Semantic similarity search across documents
- **Parameters**:
  - `query` (string, required): Search query text
  - `n_results` (integer): Number of results (1-50, default: 5)
  - `filter` (object): Metadata filter for results
  - `min_score` (number): Minimum similarity threshold (0.0-1.0)
- **Returns**: Ranked documents with scores and metadata

##### GetDocumentTool (`get_document_tool.py`)
- **Purpose**: Retrieve specific document by ID
- **Parameters**:
  - `document_id` (string, required): Document unique identifier
- **Returns**: Full document with content and metadata

##### ListDocumentsTool (`list_documents_tool.py`)
- **Purpose**: List documents with pagination and filtering
- **Parameters**:
  - `limit` (integer): Max documents to return (1-100, default: 10)
  - `offset` (integer): Pagination offset (default: 0)
  - `filter` (object): Metadata filter
  - `include_content` (boolean): Include content preview (default: false)
- **Returns**: Document list with metadata and optional content

##### MetadataSearchTool (`metadata_search_tool.py`)
- **Purpose**: Search documents by metadata fields
- **Parameters**:
  - `arxiv_id` (string): ArXiv paper identifier
  - `title` (string): Paper title or partial title
  - `authors` (array): List of author names
  - `categories` (array): ArXiv categories (e.g., ['cs.AI'])
  - `custom_filter` (object): Advanced filter queries
  - `n_results` (integer): Max results (1-100, default: 10)
- **Returns**: Documents matching metadata criteria

##### UpdateDocumentTool (`update_document_tool.py`)
- **Purpose**: Update metadata for existing documents
- **Parameters**:
  - `document_id` (string, required): Document unique identifier
  - `metadata` (object, required): Metadata fields to update/add
  - `merge` (boolean): Merge with existing metadata (default: true)
- **Returns**: Updated document with new metadata

#### Knowledge Graph Tools

##### GetCitationsTool (`get_citations_tool.py`)
- **Purpose**: Retrieve papers that cite a given paper
- **Parameters**:
  - `arxiv_id` (string, required): ArXiv paper identifier
  - `depth` (integer): Citation depth (1-3, default: 1)
  - `limit` (integer): Max citations to return (1-100, default: 10)
- **Returns**: List of citing papers with metadata

##### GetRelatedPapersTool (`get_related_papers_tool.py`)
- **Purpose**: Find papers related by multiple criteria (citations, concepts, authors)
- **Parameters**:
  - `arxiv_id` (string, required): ArXiv paper identifier
  - `include_citations` (boolean): Include citing papers (default: true)
  - `include_references` (boolean): Include referenced papers (default: true)
  - `include_same_authors` (boolean): Include same author papers (default: true)
  - `include_same_concepts` (boolean): Include papers with shared concepts (default: true)
  - `limit` (integer): Max papers per category (1-50, default: 10)
- **Returns**: Related papers grouped by relationship type

##### FindCitationPathTool (`find_citation_path_tool.py`)
- **Purpose**: Find citation path between two papers
- **Parameters**:
  - `source_arxiv_id` (string, required): Starting paper ArXiv ID
  - `target_arxiv_id` (string, required): Target paper ArXiv ID
  - `max_depth` (integer): Maximum path length (1-5, default: 3)
- **Returns**: Shortest citation path or indication that no path exists

##### GetConceptPapersTool (`get_concept_papers_tool.py`)
- **Purpose**: Find papers by technical concept or topic
- **Parameters**:
  - `concept` (string, required): Concept/topic name (e.g., "transformer", "reinforcement learning")
  - `limit` (integer): Max papers to return (1-100, default: 10)
- **Returns**: Papers referencing the specified concept

##### GetPapersByAuthorTool (`get_papers_by_author_tool.py`)
- **Purpose**: Find papers by author name
- **Parameters**:
  - `author` (string, required): Author name (partial match supported)
  - `limit` (integer): Max papers to return (1-100, default: 10)
- **Returns**: Papers by the specified author

#### External Tools

##### FetchPaperTool (`fetch_paper_tool.py`)
- **Purpose**: Fetch paper from ArXiv by ID
- **Parameters**:
  - `arxiv_id` (string, required): ArXiv paper identifier
  - `download_pdf` (boolean): Download PDF file (default: true)
- **Returns**: Paper metadata and content

##### WebSearchTool (`web_search_tool.py`)
- **Purpose**: Search the web for additional information
- **Parameters**:
  - `query` (string, required): Search query
  - `num_results` (integer): Number of results (1-10, default: 5)
- **Returns**: Web search results with titles, URLs, and snippets

## Design Patterns

### 1. Tool Implementation Pattern
```python
class MyTool(Tool):
    def __init__(self, repository: DataRepository):
        super().__init__(
            name="my_tool",
            description="Tool description for agents"
        )
        self.repository = repository

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        # Define tool parameters with validation
        return {
            "param_name": ToolParameter(
                name="param_name",
                type=ToolParameterType.STRING,
                description="Parameter description",
                required=True,
                min_length=1,
                max_length=100
            )
        }

    async def execute(self, **kwargs) -> ToolResult:
        # Tool implementation
        try:
            # Perform operation
            return ToolResult(success=True, data=result)
        except Exception as e:
            return ToolResult(success=False, error=str(e))
```

### 2. Parameter Validation
- Automatic type checking based on ToolParameterType
- Range validation for numeric parameters (min_value, max_value)
- Length validation for strings and arrays (min_length, max_length)
- Enum validation for restricted value sets
- Required parameter enforcement

### 3. Result Standardization
- All tools return `ToolResult` objects
- Consistent success/failure indicators
- Structured error messages
- Optional metadata for additional context

### 4. Registry Usage Pattern
```python
# Initialize registry with repository
registry = ToolRegistry(repository)

# Get tool schemas for LLM
schemas = registry.get_tool_schemas()

# Execute tool by name
result = await registry.execute_tool(
    "search_documents",
    query="machine learning",
    n_results=10
)
```

## Integration Points

### With ChromaDB Repository
- All tools require DataRepository instance
- Direct access to vector store operations
- Consistent query and filter interfaces

### With LLM Agents
- JSON schemas compatible with OpenAI function calling
- Structured parameter definitions for agent planning
- Clear descriptions for tool selection
- Validated inputs prevent execution errors

### With API Endpoints
- Tools can be exposed via FastAPI endpoints
- Registry provides centralized tool management
- Async execution supports concurrent operations

## Implementation Guidelines

### Creating New Tools

1. **Extend Tool Base Class**
   - Inherit from `Tool` abstract class
   - Provide clear name and description
   - Accept DataRepository in constructor

2. **Define Parameters**
   - Override `_build_parameters()` method
   - Use ToolParameter with appropriate constraints
   - Provide clear descriptions for agent understanding

3. **Implement Execute Method**
   - Must be async for consistency
   - Handle all exceptions gracefully
   - Return ToolResult with appropriate data/error

4. **Register with ToolRegistry**
   - Add to `_initialize_tools()` in registry
   - Update `__init__.py` exports
   - Consider adding to default tool set

### Best Practices

1. **Parameter Design**
   - Keep parameters simple and focused
   - Use appropriate types (avoid complex objects when possible)
   - Provide sensible defaults for optional parameters
   - Include validation constraints

2. **Error Handling**
   - Catch and wrap all exceptions
   - Provide informative error messages
   - Include context in error metadata
   - Log errors for debugging

3. **Result Formatting**
   - Structure data for easy agent consumption
   - Include relevant metadata (counts, filters applied, etc.)
   - Truncate large content appropriately
   - Maintain consistent field naming

4. **Documentation**
   - Clear tool descriptions for agent selection
   - Detailed parameter descriptions
   - Example usage in docstrings
   - Update this CLAUDE.md when adding tools

## Common Operations

### Searching Documents
```python
# Semantic search
await search_tool.execute(
    query="quantum computing applications",
    n_results=5,
    min_score=0.7
)

# Metadata search
await metadata_search_tool.execute(
    categories=["cs.AI", "cs.LG"],
    authors=["Bengio"],
    n_results=10
)
```

### Document Retrieval
```python
# Get specific document
await get_document_tool.execute(
    document_id="doc_123"
)

# List with filtering
await list_documents_tool.execute(
    limit=20,
    filter={"arxiv_id": {"$exists": True}},
    include_content=True
)
```

### Document Updates
```python
# Update document metadata (merge mode)
await update_document_tool.execute(
    document_id="doc_123",
    metadata={
        "reviewed": True,
        "tags": ["important", "ml"],
        "notes": "Key paper for project"
    },
    merge=True  # Keep existing metadata
)

# Replace all metadata
await update_document_tool.execute(
    document_id="doc_456",
    metadata={
        "title": "New Title",
        "status": "archived"
    },
    merge=False  # Replace all metadata
)
```

## Testing Considerations

1. **Mock Repository**
   - Create mock DataRepository for unit tests
   - Test parameter validation independently
   - Verify schema generation

2. **Tool Execution**
   - Test success and failure paths
   - Validate result structure
   - Check error handling

3. **Registry Operations**
   - Test tool registration/unregistration
   - Verify tool discovery
   - Test concurrent execution

## Future Enhancements

1. **Additional Tools**
   - DeleteDocumentTool for removal
   - BatchOperationsTool for bulk actions

2. **Advanced Features**
   - Tool chaining/composition
   - Conditional execution based on results
   - Tool versioning for compatibility
   - Performance metrics tracking

3. **Agent Integration**
   - Tool recommendation based on query
   - Automatic parameter inference
   - Result caching for efficiency
   - Tool usage analytics

## Configuration

Tools don't have their own configuration but inherit settings from:
- DataRepository configuration
- ChromaDB connection settings
- Embedding model configuration

## Dependencies

- `src.types.data_repository`: Repository interface
- `src.types.document`: Document types
- `src.types.search_result`: Search result types
- `src.logger`: Logging infrastructure
- Standard libraries: abc, dataclasses, typing, enum, inspect, json

## Integration with Knowledge Graph

The tools module now includes comprehensive knowledge graph integration through ArangoDB:

### Graph-Based Tools
- Citation network traversal tools
- Author-based discovery
- Concept-based paper finding
- Citation path finding between papers
- Multi-criteria related paper discovery

### Tool Composition
Tools can be combined for complex workflows:
```python
# Find papers related to a concept, then get citations
concept_papers = await registry.execute_tool("get_concept_papers", concept="transformer")
for paper in concept_papers["papers"]:
    citations = await registry.execute_tool("get_citations", arxiv_id=paper["arxiv_id"])
```

## Current State

### Implemented
- Base Tool framework with validation
- ToolRegistry with dynamic management
- **Vector Store Tools** (5 tools):
  - SearchTool for semantic search
  - GetDocumentTool for retrieval
  - ListDocumentsTool for browsing
  - MetadataSearchTool for filtered search
  - UpdateDocumentTool for metadata updates
- **Knowledge Graph Tools** (5 tools):
  - GetCitationsTool for citation retrieval
  - GetRelatedPapersTool for multi-criteria discovery
  - FindCitationPathTool for citation path finding
  - GetConceptPapersTool for concept-based search
  - GetPapersByAuthorTool for author-based discovery
- **External Tools** (2 tools):
  - FetchPaperTool for ArXiv retrieval
  - WebSearchTool for web search
- Full parameter validation system
- JSON schema generation
- Integration with chat service agent loop

### Missing/TODO
- Delete tool for document management
- Batch operation tools
- Tool usage metrics and analytics
- Caching layer for frequently used tools
- Advanced graph traversal tools (collaborative networks, citation impact metrics)