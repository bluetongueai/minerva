"""Pipeline stage for generating document embeddings."""

from typing import List, Optional
import time

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.types.llm.client import LLMClient
from src.storage.embedder import DocumentEmbedder
from src.config import get_config, EmbeddingConfig
from src.logger import get_logger

logger = get_logger(__name__)


class EmbedStage(PipelineStage):
    """Stage that generates embeddings for documents."""

    def __init__(
        self,
        llm_client: LLMClient,
        config: Optional[EmbeddingConfig] = None,
        force: bool = False,
        name: Optional[str] = None
    ):
        """
        Initialize the embed stage.

        Args:
            llm_client: LLM client for generating embeddings
            config: Embedding configuration (uses default if not provided)
            force: Whether to regenerate embeddings for documents that already have them
            name: Optional stage name
        """
        super().__init__(name or "EmbedStage")
        self.llm_client = llm_client
        self.config = config or get_config().llm.embedding
        self.force = force
        self.embedder = DocumentEmbedder(
            client=self.llm_client,
            config=self.config
        )

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """
        Generate embeddings for documents.

        Args:
            documents: List of documents to embed
            context: Optional pipeline context

        Returns:
            List of documents with embeddings
        """
        stage_start = time.time()
        logger.info(f"Generating embeddings for {len(documents)} documents")

        # Filter documents that need embeddings
        filter_start = time.time()
        if not self.force:
            docs_to_embed = [doc for doc in documents if doc.embedding is None]
            docs_with_embeddings = [doc for doc in documents if doc.embedding is not None]

            if docs_with_embeddings:
                logger.debug(f"Skipping {len(docs_with_embeddings)} documents that already have embeddings")
        else:
            docs_to_embed = documents
            docs_with_embeddings = []
        filter_time = time.time() - filter_start
        logger.debug(f"Filtered documents in {filter_time:.3f}s: {len(docs_to_embed)} to embed, {len(docs_with_embeddings)} already embedded")

        embedded_docs = []
        if docs_to_embed:
            try:
                embed_start = time.time()
                embedded_docs = await self.embedder.embed_documents(docs_to_embed)
                embed_time = time.time() - embed_start
                logger.info(
                    f"Successfully generated embeddings for {len(embedded_docs)} documents in {embed_time:.3f}s "
                    f"({embed_time/len(embedded_docs):.3f}s per document)"
                )
            except Exception as e:
                embed_time = time.time() - embed_start
                error_msg = f"Failed to generate embeddings after {embed_time:.3f}s: {e}"
                logger.error(error_msg)
                if context:
                    context.add_error(self.name, error_msg)
                raise

        # Combine embedded and already-embedded documents
        result_docs = embedded_docs + docs_with_embeddings

        stage_time = time.time() - stage_start
        if context:
            context.set_stage_output(self.name, {
                "total_documents": len(documents),
                "newly_embedded": len(embedded_docs),
                "already_embedded": len(docs_with_embeddings),
                "total_time": stage_time
            })

        logger.info(f"Embed stage complete in {stage_time:.3f}s")
        return result_docs