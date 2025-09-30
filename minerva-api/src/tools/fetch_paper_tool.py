"""Tool to fetch papers from URLs or ArXiv IDs and ingest via default pipeline."""

import re
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.types.data_repository import DataRepository
from src.fetchers.arxiv_fetcher import ArxivFetcher
from src.storage.pdf_extractor import PDFExtractor
from src.storage.pdf_storage import PDFStorage
from src.clients.base_client import LLMClient
from src.pipeline.pipeline import Pipeline
from src.config import get_config
from src.logger import get_logger

logger = get_logger(__name__)


class FetchPaperTool(Tool):
    """Fetch papers from ArXiv or PDF URLs and ingest via full pipeline."""

    def __init__(
        self,
        repository: DataRepository,
        llm_client: LLMClient,
        pipeline: Pipeline,
        pdf_storage: Optional[PDFStorage] = None,
        name: str = "fetch_paper"
    ):
        """
        Initialize fetch paper tool.

        Args:
            repository: ChromaDB repository instance
            llm_client: LLM client for embeddings
            pipeline: Default processing pipeline (for full document processing)
            pdf_storage: PDF storage instance (optional)
            name: Tool name
        """
        super().__init__(
            name=name,
            description="Fetch and ingest academic papers using the full default pipeline. "
                        "Accepts ArXiv URLs/IDs (e.g., 'https://arxiv.org/abs/2301.00234' or '2301.00234'), "
                        "direct PDF URLs (e.g., 'https://example.com/paper.pdf'), "
                        "or any URL with a PDF. "
                        "Downloads PDFs and processes through complete pipeline: extraction, "
                        "analysis, chunking, embedding, and storage in vector store and knowledge graph."
        )
        self.repository = repository
        self.llm_client = llm_client
        self.pipeline = pipeline

        # Initialize storage components
        config = get_config()
        self.pdf_storage = pdf_storage or PDFStorage(base_path=config.arxiv.pdf_dir)

        # Initialize ArXiv fetcher
        from src.fetchers.arxiv_fetcher import ArxivConfig
        self.arxiv_fetcher = ArxivFetcher(ArxivConfig(pdf_dir=config.arxiv.pdf_dir))

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Define fetch paper tool parameters."""
        return {
            "url": ToolParameter(
                name="url",
                type=ToolParameterType.STRING,
                description="ArXiv URL/ID (e.g., 'https://arxiv.org/abs/2301.00234' or '2301.00234'), "
                            "PDF URL (e.g., 'https://example.com/paper.pdf'), or any URL",
                required=True,
                min_length=1,
                max_length=500
            ),
            "force_reprocess": ToolParameter(
                name="force_reprocess",
                type=ToolParameterType.BOOLEAN,
                description="Force reprocessing even if paper already exists in database",
                required=False,
                default=False
            )
        }

    def _extract_arxiv_id(self, text: str) -> Optional[str]:
        """
        Extract ArXiv ID from URL or ID string.

        Args:
            text: Input text (URL or ID)

        Returns:
            ArXiv ID if found, None otherwise
        """
        # Pattern 1: ArXiv URL
        url_pattern = r'arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5}(?:v\d+)?)'
        url_match = re.search(url_pattern, text, re.IGNORECASE)
        if url_match:
            return url_match.group(1)

        # Pattern 2: Direct ArXiv ID
        id_pattern = r'^(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?)$'
        id_match = re.match(id_pattern, text.strip(), re.IGNORECASE)
        if id_match:
            return id_match.group(1)

        return None

    async def _download_pdf(self, url: str) -> Optional[bytes]:
        """
        Download PDF from URL.

        Args:
            url: PDF URL

        Returns:
            PDF bytes or None if failed
        """
        try:
            logger.info(f"Downloading PDF from URL: {url}")
            async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
                response = await client.get(url)
                response.raise_for_status()

                content_type = response.headers.get('content-type', '')
                if 'application/pdf' not in content_type.lower() and not url.lower().endswith('.pdf'):
                    logger.warning(f"Unexpected content type: {content_type}")

                return response.content

        except Exception as e:
            logger.error(f"Failed to download PDF from {url}: {str(e)}")
            return None

    async def execute(
        self,
        url: str,
        force_reprocess: bool = False
    ) -> ToolResult:
        """
        Execute paper fetching and ingestion through full pipeline.

        Args:
            url: ArXiv URL/ID, PDF URL, or any URL
            force_reprocess: Force reprocessing even if already exists

        Returns:
            ToolResult with ingestion status
        """
        try:
            logger.info(f"Fetching paper from: {url}")

            arxiv_id = self._extract_arxiv_id(url)
            pdf_path = None
            paper = None

            # Strategy 1: ArXiv ID detected - use ArXiv API
            if arxiv_id:
                logger.info(f"Detected ArXiv ID: {arxiv_id}")

                # Check if already exists
                if not force_reprocess:
                    existing_docs = self.repository.search_by_metadata(
                        metadata_filter={"arxiv_id": arxiv_id},
                        n_results=1
                    )
                    if existing_docs:
                        logger.info(f"Paper {arxiv_id} already exists in database")
                        return ToolResult(
                            success=True,
                            data={
                                "status": "already_exists",
                                "arxiv_id": arxiv_id,
                                "document_id": existing_docs[0].id
                            },
                            metadata={"arxiv_id": arxiv_id, "duplicate": True}
                        )

                # Fetch from ArXiv
                paper = await self.arxiv_fetcher.fetch_by_id_async(arxiv_id, download_pdf=True)

                if not paper:
                    return ToolResult(
                        success=False,
                        error=f"ArXiv paper not found: {arxiv_id}",
                        metadata={"arxiv_id": arxiv_id}
                    )

                pdf_path = Path(paper.metadata.get('pdf_path', ''))
                if not pdf_path or not pdf_path.exists():
                    return ToolResult(
                        success=False,
                        error=f"No PDF downloaded for paper: {arxiv_id}",
                        metadata={"arxiv_id": arxiv_id}
                    )

            # Strategy 2: Direct URL - download PDF
            else:
                logger.info(f"Downloading PDF from URL: {url}")

                pdf_bytes = await self._download_pdf(url)
                if not pdf_bytes:
                    return ToolResult(
                        success=False,
                        error=f"Failed to download PDF from URL: {url}",
                        metadata={"url": url}
                    )

                # Store PDF temporarily
                with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as tmp:
                    tmp.write(pdf_bytes)
                    pdf_path = Path(tmp.name)

                # Extract Paper object from PDF
                from src.types.documents.paper import Paper

                logger.debug("Extracting content from PDF")
                pdf_extractor = PDFExtractor()
                extracted_doc = pdf_extractor.extract_from_file(str(pdf_path))

                # Store PDF permanently
                filename = url.split('/')[-1] if url.split('/')[-1].endswith('.pdf') else 'paper.pdf'
                stored_path, file_hash, is_duplicate = self.pdf_storage.store_uploaded_pdf(
                    pdf_path, filename
                )

                # Clean up temp file
                pdf_path.unlink()
                pdf_path = stored_path

                # Create Paper object
                paper = Paper(
                    id=extracted_doc.id,
                    content=extracted_doc.content,
                    metadata={
                        **extracted_doc.metadata,
                        'source': 'fetch_paper_tool',
                        'source_url': url,
                        'pdf_path': str(pdf_path),
                        'file_hash': file_hash
                    },
                    arxiv_id='',
                    title=extracted_doc.metadata.get('title', 'Unknown'),
                    authors=[],
                    abstract='',
                    categories=[]
                )

            # Update paper metadata
            paper.metadata['source'] = 'fetch_paper_tool'
            paper.metadata['source_url'] = url

            # Process through full pipeline
            logger.info(f"Processing paper through default pipeline: {paper.title}")
            from src.types.pipeline.context import PipelineContext

            context = PipelineContext()
            context.metadata['llm_client'] = self.llm_client

            processed_docs = await self.pipeline.execute([paper], context)

            logger.info(f"Successfully processed paper: {len(processed_docs)} documents/chunks created")

            return ToolResult(
                success=True,
                data={
                    "status": "ingested",
                    "url": url,
                    "arxiv_id": arxiv_id or None,
                    "pdf_path": str(pdf_path),
                    "documents_created": len(processed_docs),
                    "parent_document_id": paper.id,
                    "title": paper.title,
                    "authors": paper.authors if arxiv_id else []
                },
                metadata={
                    "url": url,
                    "arxiv_id": arxiv_id,
                }
            )

        except Exception as e:
            logger.error(f"Failed to fetch and ingest paper from {url}: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Failed to fetch and ingest: {str(e)}",
                metadata={"url": url}
            )
