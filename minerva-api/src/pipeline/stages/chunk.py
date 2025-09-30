"""Pipeline stage for chunking documents into smaller pieces."""

from typing import List, Optional

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.storage.text_chunker import TextChunker
from src.config import get_config, TextChunkingConfig
from src.logger import get_logger

logger = get_logger(__name__)


class ChunkStage(PipelineStage):
    """Stage that chunks documents into smaller pieces for processing."""

    def __init__(
        self,
        config: Optional[TextChunkingConfig] = None,
        preserve_metadata: bool = True,
        name: Optional[str] = None
    ):
        """
        Initialize the chunk stage.

        Args:
            config: Text chunking configuration (uses default if not provided)
            preserve_metadata: Whether to preserve document metadata in chunks
            name: Optional stage name
        """
        super().__init__(name or "ChunkStage")
        self.config = config or get_config().text_chunking
        self.preserve_metadata = preserve_metadata
        self.chunker = TextChunker(config=self.config)

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """
        Chunk documents into smaller pieces.

        Args:
            documents: List of documents to chunk
            context: Optional pipeline context

        Returns:
            List of chunked documents
        """
        logger.info(f"Chunking {len(documents)} documents")

        chunked_docs = []
        for doc in documents:
            try:
                chunks = self.chunker.chunk_document(
                    doc,
                    preserve_metadata=self.preserve_metadata
                )
                chunked_docs.extend(chunks)
            except Exception as e:
                error_msg = f"Failed to chunk document {doc.id}: {e}"
                logger.error(error_msg)
                if context:
                    context.add_error(self.name, error_msg)
                # Continue processing other documents
                continue

        logger.info(f"Chunked {len(documents)} documents into {len(chunked_docs)} chunks")

        if context:
            context.set_stage_output(self.name, {
                "input_documents": len(documents),
                "output_chunks": len(chunked_docs),
                "avg_chunks_per_doc": len(chunked_docs) / len(documents) if documents else 0
            })

        return chunked_docs