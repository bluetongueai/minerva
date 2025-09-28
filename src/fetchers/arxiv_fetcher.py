"""ArXiv paper fetcher using the official arxiv Python library."""

import os
import re
import asyncio
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from datetime import datetime

import arxiv
from loguru import logger

from src.types.documents.paper import ArxivDocument
from src.storage.pdf_storage import PDFStorage


@dataclass
class ArxivConfig:
    """Configuration for ArXiv fetcher."""
    cache_dir: str = "data/arxiv_cache"
    pdf_dir: str = "data/pdfs"
    rate_limit_delay: float = 3.0  # seconds between requests
    max_results: int = 100
    page_size: int = 50
    num_retries: int = 5


class ArxivFetcher:
    """Fetches papers from ArXiv API and downloads PDFs."""

    def __init__(self, config: Optional[ArxivConfig] = None):
        """Initialize ArXiv fetcher with configuration."""
        self.config = config or ArxivConfig()

        # Create cache directory if it doesn't exist
        Path(self.config.cache_dir).mkdir(parents=True, exist_ok=True)

        # Initialize unified PDF storage
        self.pdf_storage = PDFStorage(self.config.pdf_dir)

        # Configure arxiv client with rate limiting
        self.client = arxiv.Client(
            page_size=self.config.page_size,
            delay_seconds=self.config.rate_limit_delay,
            num_retries=self.config.num_retries
        )

        logger.info(f"ArxivFetcher initialized with unified storage at {self.config.pdf_dir}")

    def fetch_by_id(self, arxiv_id: str, download_pdf: bool = True) -> Optional[ArxivDocument]:
        """
        Fetch a single paper by ArXiv ID.

        Args:
            arxiv_id: ArXiv paper ID (e.g., "2301.07041" or "2301.07041v1")
            download_pdf: Whether to download the PDF file

        Returns:
            ArxivDocument with metadata and optional PDF path
        """
        try:
            # Normalize ID (remove "arxiv:" prefix if present)
            arxiv_id = arxiv_id.replace("arxiv:", "").strip()

            logger.info(f"Fetching paper with ID: {arxiv_id}")

            # Search for the specific paper
            search = arxiv.Search(id_list=[arxiv_id])

            # Get the first (and only) result
            paper = next(self.client.results(search), None)

            if not paper:
                logger.warning(f"No paper found with ID: {arxiv_id}")
                return None

            # Convert to ArxivDocument
            doc = self._paper_to_document(paper)

            # Download PDF if requested
            if download_pdf:
                pdf_path = self._download_pdf(paper, arxiv_id)
                if pdf_path:
                    doc.metadata["pdf_path"] = str(pdf_path)
                    logger.info(f"PDF downloaded to: {pdf_path}")

            return doc

        except Exception as e:
            logger.error(f"Error fetching paper {arxiv_id}: {e}")
            return None

    def fetch_batch(self, arxiv_ids: List[str], download_pdfs: bool = True) -> List[ArxivDocument]:
        """
        Fetch multiple papers by their ArXiv IDs.

        Args:
            arxiv_ids: List of ArXiv paper IDs
            download_pdfs: Whether to download PDF files

        Returns:
            List of ArxivDocument objects
        """
        documents = []

        # Process in batches to respect rate limits
        for arxiv_id in arxiv_ids:
            doc = self.fetch_by_id(arxiv_id, download_pdf=download_pdfs)
            if doc:
                documents.append(doc)

        logger.info(f"Fetched {len(documents)}/{len(arxiv_ids)} papers")
        return documents

    def search(
        self,
        query: str,
        max_results: Optional[int] = None,
        sort_by: arxiv.SortCriterion = arxiv.SortCriterion.Relevance,
        sort_order: arxiv.SortOrder = arxiv.SortOrder.Descending,
        download_pdfs: bool = False
    ) -> List[ArxivDocument]:
        """
        Search ArXiv for papers matching the query.

        Args:
            query: Search query (supports ArXiv query syntax)
            max_results: Maximum number of results to return
            sort_by: Sorting criterion (Relevance, LastUpdatedDate, SubmittedDate)
            sort_order: Sort order (Ascending, Descending)
            download_pdfs: Whether to download PDFs for results

        Returns:
            List of ArxivDocument objects
        """
        try:
            max_results = max_results or self.config.max_results

            logger.info(f"Searching ArXiv with query: {query} (max_results={max_results})")

            # Create search
            search = arxiv.Search(
                query=query,
                max_results=max_results,
                sort_by=sort_by,
                sort_order=sort_order
            )

            documents = []
            for paper in self.client.results(search):
                doc = self._paper_to_document(paper)

                # Download PDF if requested
                if download_pdfs:
                    pdf_path = self._download_pdf(paper, doc.arxiv_id)
                    if pdf_path:
                        doc.metadata["pdf_path"] = str(pdf_path)

                documents.append(doc)

            logger.info(f"Found {len(documents)} papers for query: {query}")
            return documents

        except Exception as e:
            logger.error(f"Error searching ArXiv: {e}")
            return []

    def search_by_author(self, author: str, max_results: Optional[int] = None) -> List[ArxivDocument]:
        """Search for papers by author name."""
        query = f"au:{author}"
        return self.search(query, max_results=max_results)

    def search_by_title(self, title: str, max_results: Optional[int] = None) -> List[ArxivDocument]:
        """Search for papers by title."""
        query = f"ti:{title}"
        return self.search(query, max_results=max_results)

    def search_by_category(self, category: str, max_results: Optional[int] = None) -> List[ArxivDocument]:
        """Search for papers in a specific category (e.g., 'cs.AI', 'math.PR')."""
        query = f"cat:{category}"
        return self.search(query, max_results=max_results)

    async def fetch_by_id_async(self, arxiv_id: str, download_pdf: bool = True) -> Optional[ArxivDocument]:
        """Async wrapper for fetch_by_id."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.fetch_by_id, arxiv_id, download_pdf)

    async def fetch_batch_async(self, arxiv_ids: List[str], download_pdfs: bool = True) -> List[ArxivDocument]:
        """Async wrapper for fetch_batch."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.fetch_batch, arxiv_ids, download_pdfs)

    async def search_async(
        self,
        query: str,
        max_results: Optional[int] = None,
        sort_by: arxiv.SortCriterion = arxiv.SortCriterion.Relevance,
        sort_order: arxiv.SortOrder = arxiv.SortOrder.Descending,
        download_pdfs: bool = False
    ) -> List[ArxivDocument]:
        """Async wrapper for search."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.search, query, max_results, sort_by, sort_order, download_pdfs)

    def _paper_to_document(self, paper: arxiv.Result) -> ArxivDocument:
        """Convert arxiv.Result to ArxivDocument."""
        # Extract arxiv ID from the entry_id URL
        arxiv_id = paper.entry_id.split("/abs/")[-1].replace("v", "")
        if "v" in paper.entry_id:
            # Include version if present
            arxiv_id = paper.entry_id.split("/abs/")[-1]

        # Create ArxivDocument
        doc = ArxivDocument(
            id=arxiv_id,
            arxiv_id=arxiv_id,
            title=paper.title,
            authors=[author.name for author in paper.authors],
            abstract=paper.summary,
            published_date=paper.published.isoformat() if paper.published else None,
            categories=paper.categories,
            content=f"{paper.title}\n\n{paper.summary}",  # Basic content for now
            metadata={
                "entry_id": paper.entry_id,
                "pdf_url": paper.pdf_url,
                "comment": paper.comment,
                "journal_ref": paper.journal_ref,
                "doi": paper.doi,
                "primary_category": paper.primary_category,
                "updated": paper.updated.isoformat() if paper.updated else None
            }
        )

        # Add references if DOI is available
        if paper.doi:
            doc.metadata["doi"] = paper.doi

        return doc

    def _download_pdf(self, paper: arxiv.Result, arxiv_id: str) -> Optional[Path]:
        """
        Download PDF for a paper using unified storage.

        Args:
            paper: ArXiv paper result
            arxiv_id: Paper ID for filename

        Returns:
            Path to stored PDF or None if failed
        """
        try:
            # Create temp file for download
            import tempfile
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_file:
                tmp_path = Path(tmp_file.name)

            # Download to temp location
            paper.download_pdf(dirpath=str(tmp_path.parent), filename=tmp_path.name)

            if tmp_path.exists():
                # Store using unified storage with deduplication
                stored_path, file_hash, is_duplicate = self.pdf_storage.store_arxiv_pdf(tmp_path, arxiv_id)

                # Clean up temp file
                tmp_path.unlink()

                if is_duplicate:
                    logger.debug(f"Using existing PDF for {arxiv_id}: {stored_path}")
                else:
                    logger.debug(f"Stored new PDF for {arxiv_id}: {stored_path}")

                return stored_path
            else:
                logger.warning(f"PDF download failed for {arxiv_id}")
                return None

        except Exception as e:
            logger.error(f"Error downloading PDF for {arxiv_id}: {e}")
            # Clean up temp file if it exists
            if 'tmp_path' in locals() and tmp_path.exists():
                tmp_path.unlink()
            return None

    def get_cached_pdfs(self) -> Dict[str, Path]:
        """
        Get all cached PDFs from unified storage.

        Returns:
            Dictionary mapping arxiv_id to PDF path
        """
        cached = {}
        all_pdfs = self.pdf_storage.list_all_pdfs()

        # Get ArXiv PDFs from unified storage
        for pdf_info in all_pdfs.get("arxiv", []):
            pdf_path = Path(pdf_info["path"])
            # Extract ID from filename (remove version suffixes if any)
            arxiv_id = pdf_path.stem.split('_v')[0]
            cached[arxiv_id] = pdf_path

        return cached

    def get_storage_stats(self):
        """Get storage statistics for cached PDFs."""
        return self.pdf_storage.get_storage_stats()