"""Pipeline stage for ingesting documents into storage."""

from typing import List, Optional

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.types.data_repository import DataRepository
from src.logger import get_logger

logger = get_logger(__name__)


class IngestStage(PipelineStage):
    """
    Stage that ingests documents into the storage system (idempotent).

    This stage assumes documents are already chunked and embedded.
    Use ChunkStage and EmbedStage before this stage if needed.

    Uses upsert operation for idempotency - documents can be reprocessed
    multiple times without creating duplicates.
    """

    def __init__(
        self,
        data_repository: DataRepository,
        name: Optional[str] = None
    ):
        """
        Initialize the ingest stage.

        Args:
            data_repository: Data repository for document persistence
            name: Optional stage name
        """
        super().__init__(name or "IngestStage")
        self.data_repository = data_repository

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """
        Ingest documents into the storage system using upsert (idempotent).

        Args:
            documents: List of documents to ingest
            context: Optional pipeline context

        Returns:
            List of documents with updated IDs from storage
        """
        logger.info(f"Ingesting {len(documents)} documents into storage (upsert)")

        try:
            # Use upsert instead of insert for idempotency
            doc_ids = self.data_repository.upsert(documents)
            logger.info(f"Successfully upserted {len(doc_ids)} documents")

            # Update document IDs with storage-assigned IDs
            processed_docs = []
            for i, doc in enumerate(documents):
                doc.id = doc_ids[i]
                processed_docs.append(doc)

            if context:
                context.set_stage_output(self.name, {
                    "document_ids": doc_ids,
                    "documents_ingested": len(doc_ids)
                })

            return processed_docs

        except Exception as e:
            error_msg = f"Failed to ingest documents: {e}"
            logger.error(error_msg)
            if context:
                context.add_error(self.name, error_msg)
            raise
