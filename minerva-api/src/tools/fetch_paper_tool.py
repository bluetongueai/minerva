"""Tool to fetch papers using Searx and ingest via default pipeline."""

import re
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import httpx

from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.types.data_repository import DataRepository
from src.storage.pdf_extractor import PDFExtractor
from src.storage.text_chunker import TextChunker
from src.storage.embedder import DocumentEmbedder
from src.storage.pdf_storage import PDFStorage
from src.clients.base_client import LLMClient
from src.config import get_config, TextChunkingConfig, EmbeddingConfig
from src.logger import get_logger

logger = get_logger(__name__)


class FetchPaperTool(Tool):
    """Fetch papers by URL or ArXiv ID using Searx server and ingest via default pipeline."""

    def __init__(
        self,
        repository: DataRepository,
        llm_client: LLMClient,
        searx_url: str,
        pdf_storage: Optional[PDFStorage] = None,
        name: str = "fetch_paper"
    ):
        """
        Initialize fetch paper tool.

        Args:
            repository: ChromaDB repository instance
            llm_client: LLM client for embeddings
            searx_url: Base URL of running Searx server
            pdf_storage: PDF storage instance (optional)
            name: Tool name
        """
        super().__init__(
            name=name,
            description="Fetch and ingest academic papers from URLs or ArXiv IDs using Searx. "
                        "Downloads PDFs, extracts content, chunks text, generates embeddings, "
                        "and stores in the knowledge base."
        )
        self.repository = repository
        self.llm_client = llm_client
        self.searx_url = searx_url.rstrip('/')

        # Initialize storage components
        config = get_config()
        self.pdf_storage = pdf_storage or PDFStorage(base_path=config.arxiv.pdf_dir)
        self.pdf_extractor = PDFExtractor()
        self.text_chunker = TextChunker(config.text_chunking)
        self.embedder = DocumentEmbedder(llm_client, config.llm.embedding)

        self.http_client = httpx.AsyncClient(timeout=60.0, follow_redirects=True)

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Define fetch paper tool parameters."""
        return {
            "query": ToolParameter(
                name="query",
                type=ToolParameterType.STRING,
                description="URL to paper PDF, ArXiv ID (e.g., '2301.00234'), or search query for Searx",
                required=True,
                min_length=1,
                max_length=500
            ),
            "force_download": ToolParameter(
                name="force_download",
                type=ToolParameterType.BOOLEAN,
                description="Force re-download even if PDF already exists",
                required=False,
                default=False
            )
        }

    def _is_arxiv_id(self, query: str) -> bool:
        """Check if query is an ArXiv ID."""
        # Matches patterns like: 2301.00234, 2301.00234v1, arXiv:2301.00234
        pattern = r'(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?)'
        return bool(re.match(pattern, query, re.IGNORECASE))

    def _extract_arxiv_id(self, query: str) -> str:
        """Extract clean ArXiv ID from query."""
        pattern = r'(?:arxiv:)?(\d{4}\.\d{4,5})(?:v\d+)?'
        match = re.search(pattern, query, re.IGNORECASE)
        if match:
            return match.group(1)
        return query

    def _is_direct_pdf_url(self, query: str) -> bool:
        """Check if query is a direct PDF URL."""
        try:
            parsed = urlparse(query)
            return parsed.scheme in ['http', 'https'] and (
                query.lower().endswith('.pdf') or
                'arxiv.org/pdf/' in query.lower()
            )
        except Exception:
            return False

    async def _fetch_pdf_from_searx(self, query: str) -> Optional[bytes]:
        """
        Fetch PDF using Searx server.

        Args:
            query: Search query or URL

        Returns:
            PDF bytes or None if not found
        """
        try:
            # Use Searx to find the paper
            searx_search_url = f"{self.searx_url}/search"
            params = {
                "q": f"{query} filetype:pdf",
                "format": "json",
                "engines": "google,duckduckgo,arxiv"
            }

            logger.debug(f"Querying Searx: {searx_search_url}")
            response = await self.http_client.get(searx_search_url, params=params)
            response.raise_for_status()

            search_results = response.json()

            # Find first PDF result
            for result in search_results.get("results", []):
                url = result.get("url", "")
                if url.lower().endswith('.pdf') or 'arxiv.org/pdf/' in url.lower():
                    logger.info(f"Found PDF URL via Searx: {url}")
                    return await self._download_pdf(url)

            logger.warning(f"No PDF found via Searx for query: {query}")
            return None

        except Exception as e:
            logger.error(f"Searx search failed: {str(e)}")
            return None

    async def _download_pdf(self, url: str) -> bytes:
        """
        Download PDF from URL.

        Args:
            url: PDF URL

        Returns:
            PDF bytes
        """
        logger.info(f"Downloading PDF from: {url}")
        response = await self.http_client.get(url)
        response.raise_for_status()

        content_type = response.headers.get('content-type', '')
        if 'application/pdf' not in content_type.lower():
            logger.warning(f"Unexpected content type: {content_type}")

        return response.content

    async def _construct_arxiv_url(self, arxiv_id: str) -> str:
        """Construct ArXiv PDF URL from ID."""
        return f"https://arxiv.org/pdf/{arxiv_id}.pdf"

    async def execute(
        self,
        query: str,
        force_download: bool = False
    ) -> ToolResult:
        """
        Execute paper fetching and ingestion.

        Args:
            query: URL, ArXiv ID, or search query
            force_download: Force re-download if already exists

        Returns:
            ToolResult with ingestion status
        """
        try:
            logger.info(f"Fetching paper for query: {query}")

            pdf_bytes = None
            arxiv_id = None

            # Strategy 1: Direct PDF URL
            if self._is_direct_pdf_url(query):
                logger.debug("Query identified as direct PDF URL")
                pdf_bytes = await self._download_pdf(query)

                # Try to extract ArXiv ID from URL
                if 'arxiv.org' in query.lower():
                    match = re.search(r'(\d{4}\.\d{4,5})', query)
                    if match:
                        arxiv_id = match.group(1)

            # Strategy 2: ArXiv ID
            elif self._is_arxiv_id(query):
                logger.debug("Query identified as ArXiv ID")
                arxiv_id = self._extract_arxiv_id(query)
                arxiv_url = await self._construct_arxiv_url(arxiv_id)
                pdf_bytes = await self._download_pdf(arxiv_url)

            # Strategy 3: Use Searx to find PDF
            else:
                logger.debug("Using Searx to find PDF")
                pdf_bytes = await self._fetch_pdf_from_searx(query)

                # Try to extract ArXiv ID from query
                if self._is_arxiv_id(query):
                    arxiv_id = self._extract_arxiv_id(query)

            if not pdf_bytes:
                return ToolResult(
                    success=False,
                    error=f"Could not fetch PDF for query: {query}",
                    metadata={"query": query}
                )

            # Store PDF with deduplication
            logger.debug(f"Storing PDF (size: {len(pdf_bytes)} bytes)")
            with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as tmp:
                tmp.write(pdf_bytes)
                tmp_path = Path(tmp.name)

            try:
                if arxiv_id:
                    stored_path, file_hash, is_duplicate = self.pdf_storage.store_arxiv_pdf(
                        tmp_path, arxiv_id
                    )
                else:
                    # Generate a generic name for non-ArXiv papers
                    filename = f"paper_{query[:30]}.pdf".replace('/', '_')
                    stored_path, file_hash, is_duplicate = self.pdf_storage.store_uploaded_pdf(
                        tmp_path, filename
                    )

                if is_duplicate and not force_download:
                    logger.info(f"PDF already exists (duplicate): {stored_path}")
                    return ToolResult(
                        success=True,
                        data={
                            "status": "already_exists",
                            "pdf_path": str(stored_path),
                            "file_hash": file_hash
                        },
                        metadata={
                            "query": query,
                            "arxiv_id": arxiv_id,
                            "duplicate": True
                        }
                    )

                # Extract content from PDF
                logger.debug("Extracting content from PDF")
                document = self.pdf_extractor.extract_from_file(str(stored_path))

                # Add metadata
                document.metadata['source'] = 'fetch_paper_tool'
                document.metadata['query'] = query
                document.metadata['pdf_path'] = str(stored_path)
                document.metadata['file_hash'] = file_hash
                if arxiv_id:
                    document.metadata['arxiv_id'] = arxiv_id

                # Chunk the document
                logger.debug("Chunking document")
                chunks = self.text_chunker.chunk_document(document)
                logger.info(f"Created {len(chunks)} chunks")

                # Generate embeddings
                logger.debug("Generating embeddings")
                embedded_chunks = await self.embedder.embed_documents(chunks)

                # Ingest into repository
                logger.debug("Ingesting into repository")
                doc_ids = self.repository.upsert(embedded_chunks)

                logger.info(f"Successfully ingested paper: {len(doc_ids)} chunks stored")

                return ToolResult(
                    success=True,
                    data={
                        "status": "ingested",
                        "pdf_path": str(stored_path),
                        "file_hash": file_hash,
                        "chunks_created": len(chunks),
                        "document_ids": doc_ids,
                        "arxiv_id": arxiv_id
                    },
                    metadata={
                        "query": query,
                        "arxiv_id": arxiv_id,
                        "duplicate": is_duplicate
                    }
                )

            finally:
                # Clean up temporary file
                if tmp_path.exists():
                    tmp_path.unlink()

        except httpx.HTTPError as e:
            logger.error(f"HTTP error fetching paper: {str(e)}")
            return ToolResult(
                success=False,
                error=f"HTTP error: {str(e)}",
                metadata={"query": query}
            )
        except Exception as e:
            logger.error(f"Failed to fetch and ingest paper: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Failed to fetch and ingest: {str(e)}",
                metadata={"query": query}
            )

    async def cleanup(self):
        """Clean up HTTP client."""
        await self.http_client.aclose()