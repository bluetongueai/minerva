from typing import List, Optional, Callable
from src.types.document import Document
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.logger import get_logger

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
