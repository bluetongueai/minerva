"""
Text chunking module for splitting documents into semantic chunks.

This module provides various text splitting strategies optimized for RAG pipelines:
- Recursive character splitting with configurable separators
- Semantic splitting based on sentence embeddings
- Token-based splitting for model context limits
"""

from enum import Enum
from typing import List, Optional, Dict, Any, Callable
import uuid

from langchain_text_splitters import (
    RecursiveCharacterTextSplitter,
    TokenTextSplitter,
)
# SemanticChunker not available in current version
# from langchain_community.embeddings import OpenAIEmbeddings  # Not needed without SemanticChunker
import tiktoken

from src.types.document import Document
from src.config import get_config, TextChunkingConfig
from src.logger import get_logger

logger = get_logger(__name__)


class ChunkingStrategy(str, Enum):
    """Available text chunking strategies."""

    RECURSIVE = "recursive"
    SEMANTIC = "semantic"
    TOKEN = "token"


class TextChunker:
    """
    Handles document chunking with various strategies.

    This class provides flexible text splitting capabilities for creating
    optimal chunks for embedding and retrieval. It preserves document
    metadata while splitting content into smaller, semantically meaningful pieces.
    """

    def __init__(self, config: Optional[TextChunkingConfig] = None):
        """
        Initialize the TextChunker.

        Args:
            config: Text chunking configuration. Uses app config if not provided.
        """
        logger.debug("Initializing TextChunker")
        self.config = config or get_config().text_chunking
        logger.trace(f"Using config: strategy={self.config.strategy}, chunk_size={self.config.chunk_size}, overlap={self.config.chunk_overlap}")
        self._splitter = None
        self._init_splitter()
        logger.info(f"TextChunker initialized with {self.config.strategy} strategy")

    def _init_splitter(self):
        """Initialize the appropriate text splitter based on configuration."""
        logger.debug(f"Initializing splitter with strategy: {self.config.strategy}")
        strategy = ChunkingStrategy(self.config.strategy)

        if strategy == ChunkingStrategy.RECURSIVE:
            logger.trace("Creating recursive text splitter")
            self._splitter = self._create_recursive_splitter()
        elif strategy == ChunkingStrategy.SEMANTIC:
            logger.trace("Creating semantic text splitter")
            self._splitter = self._create_semantic_splitter()
        elif strategy == ChunkingStrategy.TOKEN:
            logger.trace("Creating token text splitter")
            self._splitter = self._create_token_splitter()
        else:
            logger.error(f"Unknown chunking strategy: {self.config.strategy}")
            raise ValueError(f"Unknown chunking strategy: {self.config.strategy}")

        logger.info(f"Successfully initialized {strategy.value} text splitter")

    def _create_recursive_splitter(self) -> RecursiveCharacterTextSplitter:
        """Create a recursive character text splitter."""
        logger.debug("Creating recursive character text splitter")
        length_function = self._get_length_function()

        logger.trace(f"Splitter parameters: chunk_size={self.config.chunk_size}, overlap={self.config.chunk_overlap}, "
                    f"separators={self.config.separators}, keep_separator={self.config.keep_separator}")

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.config.chunk_size,
            chunk_overlap=self.config.chunk_overlap,
            separators=self.config.separators,
            length_function=length_function,
            keep_separator=self.config.keep_separator,
            strip_whitespace=self.config.strip_whitespace,
        )

        logger.debug("Recursive splitter created successfully")
        return splitter

    def _create_semantic_splitter(self):
        """Create a semantic text splitter using sentence embeddings."""
        # SemanticChunker is not available in current version of langchain
        # Fall back to recursive splitter
        logger.warning("SemanticChunker not available, falling back to recursive splitter")
        return self._create_recursive_splitter()

    def _create_token_splitter(self) -> TokenTextSplitter:
        """Create a token-based text splitter."""
        logger.debug("Creating token-based text splitter")
        logger.trace(f"Token splitter parameters: chunk_size={self.config.chunk_size}, "
                    f"overlap={self.config.chunk_overlap}, model={self.config.model_name}")

        splitter = TokenTextSplitter(
            chunk_size=self.config.chunk_size,
            chunk_overlap=self.config.chunk_overlap,
            model_name=self.config.model_name,
        )

        logger.debug("Token splitter created successfully")
        return splitter

    def _get_length_function(self) -> Callable[[str], int]:
        """
        Get the appropriate length function based on configuration.

        Returns:
            Function to calculate text length
        """
        logger.debug(f"Getting length function: {self.config.length_function}")

        if self.config.length_function == "tiktoken":
            model_name = self.config.model_name or "gpt-4o-mini"
            logger.trace(f"Attempting to load tiktoken encoding for model: {model_name}")

            try:
                encoding = tiktoken.encoding_for_model(model_name)
                logger.debug(f"Successfully loaded tiktoken encoding for {model_name}")
                return lambda text: len(encoding.encode(text))
            except Exception as e:
                logger.warning(f"Failed to load tiktoken encoding for {model_name}: {e}. Falling back to character length.")
                return len
        else:
            logger.debug("Using character length function")
            return len

    def chunk_document(
        self,
        document: Document,
        preserve_metadata: bool = True,
        add_chunk_metadata: bool = True
    ) -> List[Document]:
        """
        Split a document into chunks.

        Args:
            document: Document to split
            preserve_metadata: Whether to preserve original document metadata
            add_chunk_metadata: Whether to add chunk-specific metadata

        Returns:
            List of Document objects representing chunks
        """
        logger.debug(f"Starting to chunk document: {document.id}")
        logger.trace(f"Document content length: {len(document.content) if document.content else 0} characters")

        if not document.content:
            logger.warning(f"Document {document.id} has no content to chunk")
            return []

        try:
            # Split the content
            logger.trace(f"Splitting content using {self.config.strategy} strategy")

            if self.config.strategy == ChunkingStrategy.SEMANTIC:
                # Semantic chunker returns documents directly
                logger.debug("Using semantic chunker to create documents")
                chunks = self._splitter.create_documents([document.content])
                text_chunks = [chunk.page_content for chunk in chunks]
                logger.trace(f"Semantic chunker produced {len(text_chunks)} raw chunks")
            else:
                # Other splitters return text strings
                logger.debug("Using text splitter to split content")
                text_chunks = self._splitter.split_text(document.content)
                logger.trace(f"Text splitter produced {len(text_chunks)} raw chunks")

            # Filter out chunks that are too small
            logger.debug(f"Filtering chunks with min size: {self.config.min_chunk_size}")
            original_count = len(text_chunks)

            text_chunks = [
                chunk for chunk in text_chunks
                if len(chunk.strip()) >= self.config.min_chunk_size
            ]

            filtered_count = original_count - len(text_chunks)
            if filtered_count > 0:
                logger.info(f"Filtered out {filtered_count} chunks below min size threshold")
            logger.trace(f"Remaining chunks after filtering: {len(text_chunks)}")

            # Calculate reference density for all chunks (for metadata tagging)
            logger.debug("Calculating reference density for chunks")
            import re
            chunk_metadata_list = []
            for chunk in text_chunks:
                # Check if chunk is primarily references
                citation_markers = len(re.findall(r'\[\d+\]', chunk))
                et_al_count = chunk.count('et al.')
                arxiv_count = chunk.lower().count('arxiv')
                year_patterns = len(re.findall(r'\(\d{4}\)', chunk))

                # Calculate reference density
                chunk_len = len(chunk)
                reference_density = (citation_markers * 10 + et_al_count * 5 + year_patterns * 3 + arxiv_count * 5) / max(chunk_len, 1)

                # Mark bibliography chunks (lowered threshold from 0.15 to 0.08)
                is_bibliography = reference_density > 0.08

                if is_bibliography:
                    logger.debug(f"Marked as bibliography chunk (density={reference_density:.3f}): {chunk[:100]}...")

                # Store metadata for later assignment
                chunk_metadata_list.append({
                    'is_bibliography': is_bibliography,
                    'reference_density': reference_density
                })

            logger.trace(f"Chunks tagged with reference density metadata: {len(text_chunks)}")

            # Create Document objects for each chunk
            logger.debug(f"Creating document objects for {len(text_chunks)} chunks")
            chunked_documents = []

            for i, chunk_text in enumerate(text_chunks):
                logger.trace(f"Processing chunk {i+1}/{len(text_chunks)}, size: {len(chunk_text)} chars")
                chunk_metadata = {}

                # Preserve original metadata
                if preserve_metadata:
                    logger.trace(f"Preserving metadata for chunk {i}")
                    chunk_metadata.update(document.metadata)

                # Add chunk-specific metadata
                if add_chunk_metadata:
                    logger.trace(f"Adding chunk-specific metadata for chunk {i}")
                    chunk_metadata.update({
                        "parent_document_id": document.id,
                        "chunk_index": i,
                        "chunk_total": len(text_chunks),
                        "chunking_strategy": self.config.strategy,
                        "chunk_size_chars": len(chunk_text),
                        "is_bibliography": chunk_metadata_list[i]['is_bibliography'],
                        "reference_density": chunk_metadata_list[i]['reference_density'],
                    })

                # Create new Document for chunk
                chunk_doc = Document(
                    id=f"{document.id}_chunk_{i}",
                    content=chunk_text.strip() if self.config.strip_whitespace else chunk_text,
                    metadata=chunk_metadata,
                    embedding=None  # Embeddings will be generated later
                )

                chunked_documents.append(chunk_doc)

            logger.info(
                f"Successfully split document {document.id} into {len(chunked_documents)} chunks "
                f"using {self.config.strategy} strategy"
            )

            # Log statistics
            if chunked_documents:
                sizes = [len(doc.content) for doc in chunked_documents]
                logger.debug(f"Chunk size statistics - Min: {min(sizes)}, Max: {max(sizes)}, "
                           f"Avg: {sum(sizes)/len(sizes):.1f} characters")

            return chunked_documents

        except Exception as e:
            logger.error(f"Error chunking document {document.id}: {e}", exc_info=True)
            raise

    def chunk_documents(
        self,
        documents: List[Document],
        preserve_metadata: bool = True,
        add_chunk_metadata: bool = True
    ) -> List[Document]:
        """
        Split multiple documents into chunks.

        Args:
            documents: List of documents to split
            preserve_metadata: Whether to preserve original document metadata
            add_chunk_metadata: Whether to add chunk-specific metadata

        Returns:
            List of all Document chunks from all input documents
        """
        logger.info(f"Starting batch chunking of {len(documents)} documents")
        all_chunks = []

        for idx, document in enumerate(documents):
            logger.debug(f"Processing document {idx+1}/{len(documents)}: {document.id}")

            chunks = self.chunk_document(
                document,
                preserve_metadata=preserve_metadata,
                add_chunk_metadata=add_chunk_metadata
            )

            logger.trace(f"Document {document.id} produced {len(chunks)} chunks")
            all_chunks.extend(chunks)

        logger.info(
            f"Successfully chunked {len(documents)} documents into {len(all_chunks)} total chunks"
        )

        # Log batch statistics
        if all_chunks:
            avg_chunks_per_doc = len(all_chunks) / len(documents)
            logger.debug(f"Average chunks per document: {avg_chunks_per_doc:.1f}")

        return all_chunks

    def estimate_chunk_count(self, text: str) -> int:
        """
        Estimate the number of chunks that will be created from text.

        Args:
            text: Text to estimate chunks for

        Returns:
            Estimated number of chunks
        """
        logger.debug("Estimating chunk count for text")

        if not text:
            logger.trace("No text provided, returning 0 chunks")
            return 0

        length_function = self._get_length_function()
        text_length = length_function(text)
        logger.trace(f"Text length: {text_length} units")

        if self.config.chunk_overlap >= self.config.chunk_size:
            logger.warning(f"Chunk overlap ({self.config.chunk_overlap}) >= chunk size ({self.config.chunk_size})")
            return 1

        # Rough estimate based on size and overlap
        effective_chunk_size = self.config.chunk_size - self.config.chunk_overlap
        estimated_chunks = max(1, (text_length // effective_chunk_size))

        logger.debug(f"Estimated {estimated_chunks} chunks for text of length {text_length}")
        logger.trace(f"Calculation: length={text_length}, effective_size={effective_chunk_size}")

        return estimated_chunks

    def update_config(self, config: TextChunkingConfig):
        """
        Update chunker configuration and reinitialize splitter.

        Args:
            config: New configuration
        """
        logger.info(f"Updating chunker configuration from {self.config.strategy} to {config.strategy}")
        logger.debug(f"New config details: chunk_size={config.chunk_size}, overlap={config.chunk_overlap}")

        self.config = config
        self._init_splitter()

        logger.info(f"Successfully updated chunker configuration to use {config.strategy} strategy")

    def get_config(self) -> Dict[str, Any]:
        """
        Get current chunker configuration.

        Returns:
            Dictionary of configuration values
        """
        return self.config.model_dump()

    @staticmethod
    def create_overlap_chunks(
        text: str,
        chunk_size: int,
        overlap: int,
        min_size: int = 100
    ) -> List[str]:
        """
        Create overlapping chunks from text using simple character splitting.

        This is a utility method for simple overlapping chunk creation
        without the need for semantic or token awareness.

        Args:
            text: Text to split
            chunk_size: Size of each chunk in characters
            overlap: Number of overlapping characters
            min_size: Minimum chunk size to keep

        Returns:
            List of text chunks
        """
        logger.debug(f"Creating overlap chunks: size={chunk_size}, overlap={overlap}, min_size={min_size}")

        if not text or chunk_size <= 0:
            logger.trace("Invalid input: empty text or non-positive chunk size")
            return []

        chunks = []
        start = 0
        text_length = len(text)
        logger.trace(f"Processing text of length {text_length}")

        while start < text_length:
            end = min(start + chunk_size, text_length)
            chunk = text[start:end]

            logger.trace(f"Created chunk at position {start}-{end}, size: {len(chunk)}")

            if len(chunk) >= min_size:
                chunks.append(chunk)
            else:
                logger.trace(f"Skipping chunk of size {len(chunk)} (below min_size {min_size})")

            if end >= text_length:
                break

            start = end - overlap

        logger.debug(f"Created {len(chunks)} overlapping chunks from text")
        return chunks
