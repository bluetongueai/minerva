"""Lambda stage for applying arbitrary functions to documents in a pipeline."""

from typing import List, Optional, Callable, Union, Type, TypeVar
import asyncio
import inspect

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.logger import get_logger

logger = get_logger(__name__)

# Type variable for Document and its subtypes
DocType = TypeVar('DocType', bound=Document)


class LambdaStage(PipelineStage):
    """
    A stage that applies an arbitrary function to each document.

    The function can be synchronous or asynchronous and should accept a Document
    (or subtype) and return a Document (or subtype). The function can also
    optionally accept the PipelineContext as a second parameter.

    Examples:
        # Simple transformation
        def uppercase_content(doc: Document) -> Document:
            doc.content = doc.content.upper()
            return doc

        # With context access
        def add_pipeline_metadata(doc: Document, context: PipelineContext) -> Document:
            doc.metadata['pipeline_id'] = context.pipeline_id
            return doc

        # Async function
        async def fetch_additional_data(doc: Document) -> Document:
            # Perform async operations
            data = await fetch_external_data(doc.id)
            doc.metadata['external_data'] = data
            return doc

        # Using subtypes
        class EnhancedDocument(Document):
            summary: str = ""

        def add_summary(doc: Document) -> EnhancedDocument:
            enhanced = EnhancedDocument(
                id=doc.id,
                content=doc.content,
                metadata=doc.metadata,
                embedding=doc.embedding
            )
            enhanced.summary = generate_summary(doc.content)
            return enhanced
    """

    def __init__(
        self,
        func: Callable[[Document, ...], Union[Document, Type[Document]]],
        name: Optional[str] = None,
        batch_size: Optional[int] = None,
        parallel: bool = False
    ):
        """
        Initialize the lambda stage.

        Args:
            func: Function to apply to each document. Can be sync or async.
                  Should accept Document (or subtype) and optionally PipelineContext.
                  Should return Document or a subtype of Document.
            name: Optional stage name (defaults to function name)
            batch_size: Optional batch size for processing documents in chunks
            parallel: If True, process documents in parallel (only for async functions)
        """
        super().__init__(name or f"Lambda_{func.__name__}")
        self.func = func
        self.batch_size = batch_size
        self.parallel = parallel
        self.is_async = asyncio.iscoroutinefunction(func)

        # Check if function accepts context parameter
        sig = inspect.signature(func)
        params = list(sig.parameters.keys())
        self.accepts_context = len(params) >= 2

        if self.parallel and not self.is_async:
            logger.warning(
                f"Stage '{self.name}': Parallel processing requires async function, "
                "falling back to sequential processing"
            )
            self.parallel = False

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """Apply the lambda function to each document."""
        logger.debug(f"Processing {len(documents)} documents with lambda function")

        processed_docs = []

        if self.batch_size:
            # Process in batches
            for i in range(0, len(documents), self.batch_size):
                batch = documents[i:i + self.batch_size]
                logger.debug(f"Processing batch {i // self.batch_size + 1} with {len(batch)} documents")
                batch_results = await self._process_batch(batch, context)
                processed_docs.extend(batch_results)
        else:
            # Process all at once
            processed_docs = await self._process_batch(documents, context)

        logger.debug(f"Lambda stage '{self.name}' processed {len(processed_docs)} documents")
        return processed_docs

    async def _process_batch(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """Process a batch of documents."""
        if self.parallel and self.is_async:
            # Process in parallel using asyncio
            tasks = []
            for doc in documents:
                if self.accepts_context:
                    tasks.append(self.func(doc, context))
                else:
                    tasks.append(self.func(doc))

            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Handle results and errors
            processed = []
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    error_msg = f"Lambda function failed for document {documents[i].id}: {result}"
                    logger.error(error_msg)
                    if context:
                        context.add_error(self.name, str(result))
                    # Skip failed documents or re-raise based on configuration
                    if context and context.metadata.get("fail_fast", False):
                        raise result
                else:
                    processed.append(result)

            return processed
        else:
            # Process sequentially
            processed = []
            for doc in documents:
                try:
                    if self.is_async:
                        if self.accepts_context:
                            result = await self.func(doc, context)
                        else:
                            result = await self.func(doc)
                    else:
                        if self.accepts_context:
                            result = self.func(doc, context)
                        else:
                            result = self.func(doc)

                    # Validate result is a Document or subtype
                    if not isinstance(result, Document):
                        raise TypeError(
                            f"Lambda function must return Document or subtype, "
                            f"got {type(result).__name__}"
                        )

                    processed.append(result)

                except Exception as e:
                    error_msg = f"Lambda function failed for document {doc.id}: {e}"
                    logger.error(error_msg)
                    if context:
                        context.add_error(self.name, str(e))

                    if context and context.metadata.get("fail_fast", False):
                        raise

            return processed
