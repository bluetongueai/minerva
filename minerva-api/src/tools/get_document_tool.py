"""Tool for retrieving specific documents by ID."""

from typing import Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.types.data_repository import DataRepository
from src.logger import get_logger

logger = get_logger(__name__)


class GetDocumentTool(Tool):
    """Retrieve a specific document by its ID from the ChromaDB store."""

    def __init__(self, repository: DataRepository, name: str = "get_document"):
        """
        Initialize get document tool.

        Args:
            repository: ChromaDB repository instance
            name: Tool name
        """
        super().__init__(
            name=name,
            description="Retrieve a specific document by its ID from the knowledge base."
        )
        self.repository = repository

    def _build_parameters(self) -> dict[str, ToolParameter]:
        """Define get document tool parameters."""
        return {
            "document_id": ToolParameter(
                name="document_id",
                type=ToolParameterType.STRING,
                description="The unique ID of the document to retrieve",
                required=True,
                min_length=1,
                max_length=200
            )
        }

    async def execute(self, document_id: str) -> ToolResult:
        """
        Execute document retrieval.

        Args:
            document_id: ID of the document to retrieve

        Returns:
            ToolResult with the document data
        """
        try:
            logger.debug(f"Retrieving document: {document_id}")

            # Get document from repository
            document = self.repository.get(document_id)

            if document is None:
                logger.warning(f"Document not found: {document_id}")
                return ToolResult(
                    success=False,
                    error=f"Document with ID '{document_id}' not found",
                    metadata={"document_id": document_id}
                )

            # Format document for output
            formatted_document = {
                "id": document.id,
                "content": document.content,
                "metadata": document.metadata,
                "has_embedding": document.embedding is not None
            }

            logger.info(f"Successfully retrieved document: {document_id}")

            return ToolResult(
                success=True,
                data=formatted_document,
                metadata={
                    "document_id": document_id,
                    "content_length": len(document.content)
                }
            )

        except Exception as e:
            logger.error(f"Failed to retrieve document: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Failed to retrieve document: {str(e)}",
                metadata={"document_id": document_id}
            )