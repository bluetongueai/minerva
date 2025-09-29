"""Tool for searching documents by metadata fields."""

from typing import Any, Dict, List, Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.types.data_repository import DataRepository
from src.logger import get_logger

logger = get_logger(__name__)


class MetadataSearchTool(Tool):
    """Search documents by specific metadata fields like arxiv_id, title, authors, etc."""

    def __init__(self, repository: DataRepository, name: str = "metadata_search"):
        """
        Initialize metadata search tool.

        Args:
            repository: ChromaDB repository instance
            name: Tool name
        """
        super().__init__(
            name=name,
            description="Search documents by metadata fields. Useful for finding papers by arxiv_id, title, authors, categories, or other metadata."
        )
        self.repository = repository

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Define metadata search tool parameters."""
        return {
            "arxiv_id": ToolParameter(
                name="arxiv_id",
                type=ToolParameterType.STRING,
                description="ArXiv paper ID to search for (e.g., '2301.00234')",
                required=False,
                default=None
            ),
            "title": ToolParameter(
                name="title",
                type=ToolParameterType.STRING,
                description="Paper title or partial title to search for",
                required=False,
                default=None
            ),
            "authors": ToolParameter(
                name="authors",
                type=ToolParameterType.ARRAY,
                description="List of author names to search for",
                required=False,
                default=None
            ),
            "categories": ToolParameter(
                name="categories",
                type=ToolParameterType.ARRAY,
                description="List of ArXiv categories to filter by (e.g., ['cs.AI', 'cs.LG'])",
                required=False,
                default=None
            ),
            "custom_filter": ToolParameter(
                name="custom_filter",
                type=ToolParameterType.OBJECT,
                description="Custom metadata filter dictionary for advanced queries",
                required=False,
                default=None
            ),
            "n_results": ToolParameter(
                name="n_results",
                type=ToolParameterType.INTEGER,
                description="Maximum number of results to return",
                required=False,
                default=10,
                min_value=1,
                max_value=100
            )
        }

    async def execute(
        self,
        arxiv_id: Optional[str] = None,
        title: Optional[str] = None,
        authors: Optional[List[str]] = None,
        categories: Optional[List[str]] = None,
        custom_filter: Optional[Dict[str, Any]] = None,
        n_results: int = 10
    ) -> ToolResult:
        """
        Execute metadata-based search.

        Args:
            arxiv_id: ArXiv paper ID
            title: Paper title or partial title
            authors: List of author names
            categories: List of ArXiv categories
            custom_filter: Custom metadata filter
            n_results: Maximum results to return

        Returns:
            ToolResult with matching documents
        """
        try:
            # Build metadata filter
            where_filter = custom_filter or {}

            if arxiv_id:
                where_filter["arxiv_id"] = arxiv_id

            if title:
                # For partial title matching, we'll use search with the title as query
                query_text = title
            else:
                query_text = ""

            if authors:
                # Check if we can filter by authors (depends on how they're stored)
                where_filter["$or"] = [{"authors": {"$contains": author}} for author in authors]

            if categories:
                # Filter by categories
                if len(categories) == 1:
                    where_filter["categories"] = {"$contains": categories[0]}
                else:
                    where_filter["$or"] = [{"categories": {"$contains": cat}} for cat in categories]

            logger.debug(f"Searching with metadata filter: {where_filter}")

            # Perform search
            search_results = self.repository.search(
                query_text=query_text if title else "",
                n_results=n_results,
                where=where_filter if where_filter else None
            )

            # Format results
            formatted_results = []
            for i, result in enumerate(search_results):
                doc = result.document
                formatted_result = {
                    "rank": i + 1,
                    "document_id": doc.id,
                    "metadata": doc.metadata,
                    "content_preview": doc.content[:300] + "..." if len(doc.content) > 300 else doc.content
                }

                # Add specific metadata fields if they exist
                if "arxiv_id" in doc.metadata:
                    formatted_result["arxiv_id"] = doc.metadata["arxiv_id"]
                if "title" in doc.metadata:
                    formatted_result["title"] = doc.metadata["title"]
                if "authors" in doc.metadata:
                    formatted_result["authors"] = doc.metadata["authors"]
                if "categories" in doc.metadata:
                    formatted_result["categories"] = doc.metadata["categories"]

                formatted_results.append(formatted_result)

            logger.info(f"Found {len(formatted_results)} documents matching metadata criteria")

            return ToolResult(
                success=True,
                data=formatted_results,
                metadata={
                    "total_results": len(formatted_results),
                    "search_criteria": {
                        "arxiv_id": arxiv_id,
                        "title": title,
                        "authors": authors,
                        "categories": categories,
                        "has_custom_filter": custom_filter is not None
                    }
                }
            )

        except Exception as e:
            logger.error(f"Metadata search failed: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Metadata search failed: {str(e)}",
                metadata={
                    "search_criteria": {
                        "arxiv_id": arxiv_id,
                        "title": title,
                        "authors": authors,
                        "categories": categories
                    }
                }
            )