"""Base classes for the pipeline processing system."""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, TypeVar, Generic, Callable
from dataclasses import dataclass, field
import asyncio
from datetime import datetime
import uuid

from src.types.document import Document
from src.logger import get_logger
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext

logger = get_logger(__name__)


class ConditionalStage(PipelineStage):
    """A stage that conditionally processes documents based on a predicate."""

    def __init__(
        self,
        condition: Callable[[Document], bool],
        stage: PipelineStage,
        name: Optional[str] = None
    ):
        """
        Initialize a conditional stage.

        Args:
            condition: Function that returns True if document should be processed
            stage: Stage to apply to matching documents
            name: Optional stage name
        """
        super().__init__(name or f"Conditional_{stage.name}")
        self.condition = condition
        self.stage = stage

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """Process only documents that match the condition."""
        matching = []
        non_matching = []

        for doc in documents:
            if self.condition(doc):
                matching.append(doc)
            else:
                non_matching.append(doc)

        logger.debug(
            f"Conditional stage '{self.name}': {len(matching)} matching, "
            f"{len(non_matching)} non-matching documents"
        )

        if matching:
            processed = await self.stage.process(matching, context)
            return processed + non_matching
        else:
            return non_matching


class ParallelStage(PipelineStage):
    """A stage that runs multiple stages in parallel and combines results."""

    def __init__(
        self,
        stages: List[PipelineStage],
        combiner: Optional[Callable[[List[List[Document]]], List[Document]]] = None,
        name: Optional[str] = None
    ):
        """
        Initialize a parallel stage.

        Args:
            stages: Stages to run in parallel
            combiner: Function to combine results (default: concatenate)
            name: Optional stage name
        """
        super().__init__(name or "ParallelStage")
        self.stages = stages
        self.combiner = combiner or self._default_combiner

    @staticmethod
    def _default_combiner(results: List[List[Document]]) -> List[Document]:
        """Default combiner that concatenates all results."""
        combined = []
        for result in results:
            combined.extend(result)
        return combined

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """Process documents through all stages in parallel."""
        logger.debug(f"Running {len(self.stages)} stages in parallel")

        tasks = [
            stage.process(documents.copy(), context)
            for stage in self.stages
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        valid_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                error_msg = f"Parallel stage {self.stages[i].name} failed: {result}"
                logger.error(error_msg)
                if context:
                    context.add_error(self.stages[i].name, str(result))
            else:
                valid_results.append(result)

        return self.combiner(valid_results)
