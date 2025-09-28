"""Pipeline stage for fetching ArXiv papers."""

from typing import Any, Dict, List, Optional
from pathlib import Path

from loguru import logger

from src.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.documents.paper import ArxivDocument
from src.fetchers.arxiv_fetcher import ArxivFetcher, ArxivConfig


class FetchArxivStage(PipelineStage):
    """
    Pipeline stage that fetches papers from ArXiv.

    This stage can:
    1. Fetch papers by ArXiv IDs
    2. Search for papers by query
    3. Download PDFs automatically
    4. Pass documents to next stages in pipeline
    """

    def __init__(
        self,
        fetcher: Optional[ArxivFetcher] = None,
        config: Optional[ArxivConfig] = None,
        download_pdfs: bool = True,
        **kwargs
    ):
        """
        Initialize the fetch stage.

        Args:
            fetcher: Optional pre-configured ArxivFetcher instance
            config: Optional ArxivConfig for creating new fetcher
            download_pdfs: Whether to download PDFs automatically
        """
        super().__init__(**kwargs)
        self.fetcher = fetcher or ArxivFetcher(config or ArxivConfig())
        self.download_pdfs = download_pdfs

    @property
    def name(self) -> str:
        """Return the stage name."""
        return "fetch_arxiv"

    @property
    def description(self) -> str:
        """Return stage description."""
        return "Fetches papers from ArXiv API and optionally downloads PDFs"

    async def process(self, data: Any, context: PipelineContext) -> Any:
        """
        Process fetch requests.

        Expected input formats:
        1. String arxiv_id: "2301.07041"
        2. List of arxiv_ids: ["2301.07041", "2301.08727"]
        3. Dict with search query: {"query": "quantum computing", "max_results": 10}
        4. Dict with arxiv_ids: {"arxiv_ids": ["2301.07041"]}

        Returns:
            Single ArxivDocument or List[ArxivDocument]
        """
        try:
            # Single ArXiv ID
            if isinstance(data, str):
                logger.info(f"Fetching single paper: {data}")
                doc = await self.fetcher.fetch_by_id_async(data, download_pdf=self.download_pdfs)
                if doc:
                    context.metadata["fetched_count"] = 1
                    context.metadata["arxiv_id"] = data
                return doc

            # List of ArXiv IDs
            elif isinstance(data, list):
                logger.info(f"Fetching {len(data)} papers")
                docs = await self.fetcher.fetch_batch_async(data, download_pdfs=self.download_pdfs)
                context.metadata["fetched_count"] = len(docs)
                context.metadata["arxiv_ids"] = data
                return docs

            # Dictionary with fetch parameters
            elif isinstance(data, dict):
                # Fetch by IDs
                if "arxiv_ids" in data:
                    arxiv_ids = data["arxiv_ids"]
                    logger.info(f"Fetching {len(arxiv_ids)} papers from dict")
                    docs = await self.fetcher.fetch_batch_async(arxiv_ids, download_pdfs=self.download_pdfs)
                    context.metadata["fetched_count"] = len(docs)
                    return docs

                # Fetch by single ID
                elif "arxiv_id" in data:
                    arxiv_id = data["arxiv_id"]
                    logger.info(f"Fetching single paper from dict: {arxiv_id}")
                    doc = await self.fetcher.fetch_by_id_async(arxiv_id, download_pdf=self.download_pdfs)
                    if doc:
                        context.metadata["fetched_count"] = 1
                    return doc

                # Search query
                elif "query" in data:
                    query = data["query"]
                    max_results = data.get("max_results", 10)
                    logger.info(f"Searching ArXiv: {query} (max={max_results})")

                    docs = await self.fetcher.search_async(
                        query=query,
                        max_results=max_results,
                        download_pdfs=self.download_pdfs
                    )
                    context.metadata["fetched_count"] = len(docs)
                    context.metadata["search_query"] = query
                    return docs

                # Author search
                elif "author" in data:
                    author = data["author"]
                    max_results = data.get("max_results", 10)
                    logger.info(f"Searching by author: {author}")

                    docs = await self.fetcher.search_async(
                        query=f"au:{author}",
                        max_results=max_results,
                        download_pdfs=self.download_pdfs
                    )
                    context.metadata["fetched_count"] = len(docs)
                    context.metadata["author_search"] = author
                    return docs

                # Title search
                elif "title" in data:
                    title = data["title"]
                    max_results = data.get("max_results", 10)
                    logger.info(f"Searching by title: {title}")

                    docs = await self.fetcher.search_async(
                        query=f"ti:{title}",
                        max_results=max_results,
                        download_pdfs=self.download_pdfs
                    )
                    context.metadata["fetched_count"] = len(docs)
                    context.metadata["title_search"] = title
                    return docs

                # Category search
                elif "category" in data:
                    category = data["category"]
                    max_results = data.get("max_results", 10)
                    logger.info(f"Searching by category: {category}")

                    docs = await self.fetcher.search_async(
                        query=f"cat:{category}",
                        max_results=max_results,
                        download_pdfs=self.download_pdfs
                    )
                    context.metadata["fetched_count"] = len(docs)
                    context.metadata["category_search"] = category
                    return docs

                else:
                    logger.warning(f"Unknown dict format for fetch stage: {data.keys()}")
                    return None

            # Pass through if already an ArxivDocument
            elif isinstance(data, ArxivDocument):
                logger.debug("Passing through existing ArxivDocument")
                return data

            else:
                logger.warning(f"Unsupported data type for fetch stage: {type(data)}")
                return None

        except Exception as e:
            logger.error(f"Error in fetch stage: {e}")
            context.metadata["error"] = str(e)
            return None

    def validate_input(self, data: Any) -> bool:
        """Validate that input can be processed."""
        if isinstance(data, (str, list, dict, ArxivDocument)):
            return True
        return False

    def validate_output(self, data: Any) -> bool:
        """Validate that output is correct format."""
        if data is None:
            return True  # Allow None for failed fetches
        if isinstance(data, ArxivDocument):
            return True
        if isinstance(data, list):
            return all(isinstance(d, ArxivDocument) for d in data)
        return False