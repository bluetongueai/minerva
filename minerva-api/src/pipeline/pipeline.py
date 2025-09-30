from typing import List, Optional
from datetime import datetime
from src.types.document import Document
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.logger import get_logger

logger = get_logger(__name__)


class Pipeline:
    """A pipeline that executes stages in sequence."""

    def __init__(self, stages: Optional[List[PipelineStage]] = None):
        """
        Initialize a pipeline.

        Args:
            stages: Initial list of stages
        """
        self.stages: List[PipelineStage] = stages or []
        self._context: Optional[PipelineContext] = None

    def add_stage(self, stage: PipelineStage) -> "Pipeline":
        """
        Add a stage to the pipeline.

        Args:
            stage: Stage to add

        Returns:
            Self for chaining
        """
        self.stages.append(stage)
        logger.debug(f"Added stage '{stage.name}' to pipeline")
        return self

    def remove_stage(self, stage_name: str) -> "Pipeline":
        """
        Remove a stage from the pipeline by name.

        Args:
            stage_name: Name of the stage to remove

        Returns:
            Self for chaining
        """
        self.stages = [s for s in self.stages if s.name != stage_name]
        logger.debug(f"Removed stage '{stage_name}' from pipeline")
        return self

    async def execute(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """
        Execute the pipeline on a list of documents.

        Args:
            documents: Input documents
            context: Optional context (creates new if not provided)

        Returns:
            Processed documents
        """
        if not self.stages:
            logger.warning("Pipeline has no stages")
            return documents

        self._context = context or PipelineContext()
        current_docs = documents

        logger.info(f"Starting pipeline execution with {len(documents)} documents")
        logger.debug(f"Pipeline has {len(self.stages)} stages")

        for stage in self.stages:
            try:
                logger.debug(f"Executing stage '{stage.name}'")
                stage_start = datetime.now()

                current_docs = await stage(current_docs, self._context)

                stage_duration = (datetime.now() - stage_start).total_seconds()
                logger.info(
                    f"Stage '{stage.name}' processed {len(current_docs)} documents "
                    f"in {stage_duration:.2f}s"
                )

                if not current_docs:
                    logger.warning(f"Stage '{stage.name}' returned no documents")

            except Exception as e:
                error_msg = f"Stage '{stage.name}' failed: {str(e)}"
                logger.error(f"Stage '{stage.name}' failed", exc_info=True)
                self._context.add_error(stage.name, str(e))

                if self._should_fail_fast():
                    raise RuntimeError(error_msg) from e

        total_duration = (datetime.now() - self._context.start_time).total_seconds()
        logger.info(
            f"Pipeline execution complete: {len(current_docs)} documents "
            f"in {total_duration:.2f}s"
        )

        if self._context.errors:
            logger.warning(f"Pipeline completed with {len(self._context.errors)} errors")

        return current_docs

    def _should_fail_fast(self) -> bool:
        """Determine if pipeline should fail on first error."""
        return self._context.metadata.get("fail_fast", False)

    async def cleanup(self) -> None:
        """Clean up all pipeline stages."""
        logger.debug("Cleaning up pipeline stages")
        for stage in self.stages:
            await stage.cleanup()

    def get_context(self) -> Optional[PipelineContext]:
        """Get the current pipeline context."""
        return self._context

    def __len__(self) -> int:
        """Get the number of stages in the pipeline."""
        return len(self.stages)

    def __repr__(self) -> str:
        """String representation of the pipeline."""
        stage_names = [s.name for s in self.stages]
        return f"Pipeline(stages={stage_names})"
