from abc import ABC, abstractmethod
from typing import List, Optional
from src.types.document import Document
from src.types.pipeline.context import PipelineContext
from src.logger import get_logger

logger = get_logger(__name__)


class PipelineStage(ABC):
    """Abstract base class for pipeline stages."""

    def __init__(self, name: Optional[str] = None, **config):
        """
        Initialize a pipeline stage.

        Args:
            name: Optional name for the stage (defaults to class name)
            **config: Configuration parameters for the stage
        """
        self.name = name or self.__class__.__name__
        self.config = config
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize the stage (called once before first execution)."""
        if not self._initialized:
            await self._initialize()
            self._initialized = True
            logger.debug(f"Stage '{self.name}' initialized")

    async def _initialize(self) -> None:
        """Override this method for custom initialization logic."""
        pass

    async def cleanup(self) -> None:
        """Clean up stage resources."""
        await self._cleanup()
        self._initialized = False
        logger.debug(f"Stage '{self.name}' cleaned up")

    async def _cleanup(self) -> None:
        """Override this method for custom cleanup logic."""
        pass

    @abstractmethod
    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """
        Process a list of documents.

        Args:
            documents: Input documents to process
            context: Optional pipeline context for sharing state

        Returns:
            List of processed documents
        """
        pass

    async def __call__(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """Make the stage callable."""
        await self.initialize()
        return await self.process(documents, context)

    def __repr__(self) -> str:
        """String representation of the stage."""
        return f"{self.__class__.__name__}(name='{self.name}')"
