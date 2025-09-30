from typing import List, Optional, Callable
from src.types.document import Document
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.logger import get_logger

logger = get_logger(__name__)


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
