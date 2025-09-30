"""Builder pattern implementation for constructing pipelines."""

from typing import List, Optional, Callable, Any, Dict
from src.pipeline.pipeline import Pipeline
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.logger import get_logger

logger = get_logger(__name__)


class PipelineBuilder:
    """Fluent builder for constructing pipelines."""

    def __init__(self):
        """Initialize the pipeline builder."""
        self._stages: List[PipelineStage] = []
        self._name: Optional[str] = None
        self._metadata: Dict[str, Any] = {}

    def named(self, name: str) -> "PipelineBuilder":
        """
        Set the name of the pipeline.

        Args:
            name: Pipeline name

        Returns:
            Self for chaining
        """
        self._name = name
        logger.debug(f"Pipeline named: {name}")
        return self

    def with_metadata(self, **metadata) -> "PipelineBuilder":
        """
        Add metadata to the pipeline.

        Args:
            **metadata: Key-value pairs to add to metadata

        Returns:
            Self for chaining
        """
        self._metadata.update(metadata)
        return self

    def add(self, stage: PipelineStage) -> "PipelineBuilder":
        """
        Add a stage to the pipeline.

        Args:
            stage: Stage to add

        Returns:
            Self for chaining
        """
        self._stages.append(stage)
        logger.debug(f"Added stage '{stage.name}' to builder")
        return self

    def build(self) -> Pipeline:
        """
        Build the pipeline.

        Returns:
            Constructed pipeline
        """
        if not self._stages:
            logger.warning("Building empty pipeline")

        pipeline = Pipeline(self._stages.copy())

        if self._name:
            pipeline.name = self._name

        logger.info(f"Built pipeline with {len(self._stages)} stages")
        return pipeline

    def clear(self) -> "PipelineBuilder":
        """
        Clear all stages from the builder.

        Returns:
            Self for chaining
        """
        self._stages.clear()
        self._metadata.clear()
        self._name = None
        logger.debug("Cleared pipeline builder")
        return self
