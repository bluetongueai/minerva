"""Tool for updating document metadata in ChromaDB."""

from typing import Any, Dict, Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.types.data_repository import DataRepository
from src.types.document import Document
from src.logger import get_logger

logger = get_logger(__name__)


class UpdateDocumentTool(Tool):
    """Update metadata for existing documents in the ChromaDB store."""

    def __init__(self, repository: DataRepository, name: str = "update_document"):
        """
        Initialize update document tool.

        Args:
            repository: ChromaDB repository instance
            name: Tool name
        """
        super().__init__(
            name=name,
            description="Update metadata for an existing document in the knowledge base. Can add new metadata fields or modify existing ones."
        )
        self.repository = repository

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Define update document tool parameters."""
        return {
            "document_id": ToolParameter(
                name="document_id",
                type=ToolParameterType.STRING,
                description="The unique ID of the document to update",
                required=True,
                min_length=1,
                max_length=200
            ),
            "metadata": ToolParameter(
                name="metadata",
                type=ToolParameterType.OBJECT,
                description="Metadata fields to update or add. Existing fields will be overwritten, new fields will be added.",
                required=True
            ),
            "merge": ToolParameter(
                name="merge",
                type=ToolParameterType.BOOLEAN,
                description="If true, merge with existing metadata. If false, replace all metadata.",
                required=False,
                default=True
            )
        }

    async def execute(
        self,
        document_id: str,
        metadata: Dict[str, Any],
        merge: bool = True
    ) -> ToolResult:
        """
        Execute document metadata update.

        Args:
            document_id: ID of the document to update
            metadata: New metadata to apply
            merge: Whether to merge with existing metadata or replace

        Returns:
            ToolResult with the updated document data
        """
        try:
            logger.debug(f"Updating document: {document_id}")

            # First, retrieve the existing document
            existing_doc = self.repository.get(document_id)

            if existing_doc is None:
                logger.warning(f"Document not found: {document_id}")
                return ToolResult(
                    success=False,
                    error=f"Document with ID '{document_id}' not found",
                    metadata={"document_id": document_id}
                )

            # Prepare updated metadata
            if merge:
                # Merge with existing metadata
                updated_metadata = {**existing_doc.metadata, **metadata}
                logger.debug(f"Merging metadata: {len(metadata)} fields")
            else:
                # Replace all metadata
                updated_metadata = metadata
                logger.debug(f"Replacing all metadata with {len(metadata)} fields")

            # Create updated document
            updated_doc = Document(
                id=existing_doc.id,
                content=existing_doc.content,
                metadata=updated_metadata,
                embedding=existing_doc.embedding
            )

            # Update in repository
            self.repository.update(updated_doc)

            logger.info(f"Successfully updated document: {document_id}")

            # Format response
            return ToolResult(
                success=True,
                data={
                    "id": updated_doc.id,
                    "metadata": updated_doc.metadata,
                    "metadata_fields_count": len(updated_doc.metadata),
                    "merge_mode": merge,
                    "updated_fields": list(metadata.keys())
                },
                metadata={
                    "document_id": document_id,
                    "fields_updated": len(metadata),
                    "merge": merge
                }
            )

        except Exception as e:
            logger.error(f"Failed to update document: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Failed to update document: {str(e)}",
                metadata={"document_id": document_id}
            )