"""Search tool for querying ChromaDB."""

from typing import Any, Dict, List, Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.types.data_repository import DataRepository
from src.types.search_result import SearchResult
from src.logger import get_logger

logger = get_logger(__name__)


class SearchTool(Tool):
    """Search documents in the ChromaDB vector store using semantic similarity."""

    def __init__(self, repository: DataRepository = None, hybrid_search_service=None, name: str = "search_documents"):
        """
        Initialize search tool.

        Args:
            repository: ChromaDB repository instance (deprecated, use hybrid_search_service)
            hybrid_search_service: HybridSearchService instance for searches
            name: Tool name
        """
        super().__init__(
            name=name,
            description="Search for documents in the knowledge base using semantic similarity. Returns relevant documents based on the query."
        )
        self.repository = repository
        self.hybrid_search_service = hybrid_search_service

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Define search tool parameters."""
        return {
            "query": ToolParameter(
                name="query",
                type=ToolParameterType.STRING,
                description="Search query text to find relevant documents",
                required=True,
                min_length=1,
                max_length=1000
            ),
            "n_results": ToolParameter(
                name="n_results",
                type=ToolParameterType.INTEGER,
                description="Number of results to return",
                required=False,
                default=5,
                min_value=1,
                max_value=50
            ),
            "filter": ToolParameter(
                name="filter",
                type=ToolParameterType.OBJECT,
                description="Metadata filter to apply to search results (e.g., {'arxiv_id': '2301.00234'})",
                required=False,
                default=None
            ),
            "min_score": ToolParameter(
                name="min_score",
                type=ToolParameterType.NUMBER,
                description="Minimum similarity score threshold (0.0 to 1.0)",
                required=False,
                default=None,
                min_value=0.0,
                max_value=1.0
            )
        }

    async def execute(
        self,
        query: str,
        n_results: int = 5,
        filter: Optional[Dict[str, Any]] = None,
        min_score: Optional[float] = None
    ) -> ToolResult:
        """
        Execute document search.

        Args:
            query: Search query text
            n_results: Number of results to return
            filter: Optional metadata filter
            min_score: Optional minimum similarity score

        Returns:
            ToolResult with search results
        """
        try:
            logger.debug(f"Searching for: {query[:100]}...")

            # Use hybrid search service if available
            if self.hybrid_search_service:
                search_results = await self.hybrid_search_service.search(
                    query=query,
                    n_results=n_results,
                    metadata_filter=filter
                )
            else:
                # Fallback to direct repository search (requires embedding function)
                search_results = self.repository.search(
                    query_text=query,
                    n_results=n_results,
                    where=filter
                )

            # Filter by minimum score if specified
            if min_score is not None:
                search_results = [
                    r for r in search_results
                    if r.score is not None and r.score >= min_score
                ]

            # Format results for output
            formatted_results = []
            for i, result in enumerate(search_results):
                formatted_result = {
                    "rank": i + 1,
                    "document_id": result.document.id,
                    "content": result.document.content[:500],  # Truncate content
                    "score": result.score,
                    "metadata": result.document.metadata
                }
                formatted_results.append(formatted_result)

            logger.info(f"Found {len(formatted_results)} results for query")

            return ToolResult(
                success=True,
                data=formatted_results,
                metadata={
                    "total_results": len(formatted_results),
                    "query": query,
                    "filter_applied": filter is not None,
                    "min_score_applied": min_score is not None
                }
            )

        except Exception as e:
            logger.error(f"Search failed: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Search failed: {str(e)}",
                metadata={"query": query}
            )