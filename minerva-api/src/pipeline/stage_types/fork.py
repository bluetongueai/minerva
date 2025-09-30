"""Fork stage for bifurcating pipeline flow into multiple parallel paths."""

from typing import List, Optional
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.logger import get_logger

logger = get_logger(__name__)


class ForkStage(PipelineStage):
    """
    Fork stage that processes documents through multiple parallel pipelines.

    Each fork receives a copy of the input documents and processes them independently.
    All outputs from all forks are combined and returned.

    Example:
        # Store full overview + chunked versions
        fork = ForkStage([
            [EmbedStage(...), IngestStage(...)],  # Path 1: Embed and store whole doc
            [ChunkStage(...), EmbedStage(...), IngestStage(...)]  # Path 2: Chunk, embed, store
        ])
    """

    def __init__(
        self,
        paths: List[List[PipelineStage]],
        name: Optional[str] = None
    ):
        """
        Initialize fork stage.

        Args:
            paths: List of stage paths, each path is a list of stages to execute sequentially
            name: Optional stage name
        """
        super().__init__(name or "ForkStage")
        self.paths = paths

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """
        Process documents through all fork paths in parallel.

        Args:
            documents: Input documents
            context: Pipeline context

        Returns:
            Combined outputs from all fork paths
        """
        import asyncio

        logger.info(f"ForkStage: Starting with {len(documents)} documents into {len(self.paths)} paths")
        logger.debug(f"Fork paths: {[[s.name for s in path] for path in self.paths]}")

        async def execute_path(path: List[PipelineStage], docs: List[Document]) -> List[Document]:
            """Execute a single fork path sequentially."""
            logger.info(f"ForkStage: Executing path with {len(path)} stages on {len(docs)} documents")
            current_docs = docs
            for i, stage in enumerate(path):
                try:
                    logger.info(f"ForkStage: Path stage {i+1}/{len(path)}: {stage.name} starting")
                    await stage.initialize()
                    current_docs = await stage.process(current_docs, context)
                    logger.info(f"ForkStage: Path stage {i+1}/{len(path)}: {stage.name} completed with {len(current_docs)} documents")
                except Exception as e:
                    logger.error(f"Stage {stage.name} failed in fork path: {e}", exc_info=True)
                    if context:
                        context.add_error(f"{self.name}.{stage.name}", str(e))
                    raise
            return current_docs

        # Execute all paths in parallel
        tasks = [execute_path(path, documents.copy()) for path in self.paths]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Combine results from all paths
        combined_docs = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Fork path {i} failed: {result}")
                if context:
                    context.add_error(f"{self.name}.path_{i}", str(result))
            else:
                combined_docs.extend(result)
                logger.debug(f"Fork path {i} produced {len(result)} documents")

        logger.info(f"Fork complete: {len(documents)} input → {len(combined_docs)} output documents")

        return combined_docs