"""Tool for listing documents in the ChromaDB store."""

from typing import Optional, Dict, Any
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.types.data_repository import DataRepository
from src.logger import get_logger

logger = get_logger(__name__)


class ListDocumentsTool(Tool):
    """List documents in the ChromaDB store with optional filtering."""

    def __init__(self, repository: DataRepository, name: str = "list_documents"):
        """
        Initialize list documents tool.

        Args:
            repository: ChromaDB repository instance
            name: Tool name
        """
        super().__init__(
            name=name,
            description="List documents in the knowledge base with optional limit and metadata filtering."
        )
        self.repository = repository

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Define list documents tool parameters."""
        return {
            "limit": ToolParameter(
                name="limit",
                type=ToolParameterType.INTEGER,
                description="Maximum number of documents to return",
                required=False,
                default=10,
                min_value=1,
                max_value=100
            ),
            "offset": ToolParameter(
                name="offset",
                type=ToolParameterType.INTEGER,
                description="Number of documents to skip (for pagination)",
                required=False,
                default=0,
                min_value=0
            ),
            "filter": ToolParameter(
                name="filter",
                type=ToolParameterType.OBJECT,
                description="Metadata filter to apply (e.g., {'categories': ['cs.AI']})",
                required=False,
                default=None
            ),
            "include_content": ToolParameter(
                name="include_content",
                type=ToolParameterType.BOOLEAN,
                description="Whether to include document content (truncated) in response",
                required=False,
                default=False
            )
        }

    async def execute(
        self,
        limit: int = 10,
        offset: int = 0,
        filter: Optional[Dict[str, Any]] = None,
        include_content: bool = False
    ) -> ToolResult:
        """
        Execute document listing.

        Args:
            limit: Maximum number of documents to return
            offset: Number of documents to skip
            filter: Optional metadata filter
            include_content: Whether to include truncated content

        Returns:
            ToolResult with list of documents
        """
        try:
            logger.debug(f"Listing documents with limit={limit}, offset={offset}")

            # Get total count
            total_count = self.repository.count()

            # Get documents from repository
            if filter:
                # If filter is provided, use search with empty query
                search_results = self.repository.search(
                    query_text="",
                    n_results=limit,
                    where=filter
                )
                documents = [r.document for r in search_results]
            else:
                # Use list_all for unfiltered listing
                documents = self.repository.list_all(limit=limit, offset=offset)

            # Format documents for output
            formatted_documents = []
            for doc in documents:
                formatted_doc = {
                    "id": doc.id,
                    "metadata": doc.metadata
                }

                if include_content:
                    # Include truncated content
                    formatted_doc["content_preview"] = doc.content[:200] + "..." if len(doc.content) > 200 else doc.content

                formatted_documents.append(formatted_doc)

            logger.info(f"Listed {len(formatted_documents)} documents")

            return ToolResult(
                success=True,
                data=formatted_documents,
                metadata={
                    "total_documents": total_count,
                    "returned_documents": len(formatted_documents),
                    "limit": limit,
                    "offset": offset,
                    "filter_applied": filter is not None,
                    "has_more": (offset + len(formatted_documents)) < total_count
                }
            )

        except Exception as e:
            logger.error(f"Failed to list documents: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Failed to list documents: {str(e)}",
                metadata={"limit": limit, "offset": offset}
            )