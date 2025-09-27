"""Storage engine for processing PDF documents into the ChromaDB vector store."""

import asyncio
from pathlib import Path
from typing import List, Optional, Dict, Any, Union
import uuid

from src.storage.chromadb_store import ChromaDBStore
from src.storage.pdf_extractor import PDFExtractor
from src.storage.text_chunker import TextChunker
from src.storage.embedder import DocumentEmbedder
from src.types.document import Document
from src.types.search_result import SearchResult
from src.types.data_repository import DataRepository
from src.types.llm.client import LLMClient
from src.config import get_config, AppConfig, TextChunkingConfig, EmbeddingConfig
from src.logger import get_logger

logger = get_logger(__name__)


class StorageEngine(DataRepository):
    """
    Storage engine that processes PDF files and stores them in ChromaDB.

    This engine implements the same interface as ChromaDBStore but adds
    PDF processing capabilities including extraction, chunking, and embedding.
    """

    def __init__(
        self,
        llm_client: LLMClient,
        collection_name: Optional[str] = None,
        persist_directory: Optional[str] = None,
        config: Optional[AppConfig] = None
    ):
        """
        Initialize the storage engine.

        Args:
            llm_client: LLM client for generating embeddings
            collection_name: Name of the ChromaDB collection
            persist_directory: Directory to persist the database
            config: Application configuration
        """
        logger.info("Initializing StorageEngine")

        # Load configuration
        self.config = config or get_config()
        logger.debug(f"Using configuration: environment={self.config.environment}, debug={self.config.debug}")

        # Initialize components
        self.llm_client = llm_client
        logger.trace(f"LLM client provider: {llm_client.get_provider().value}")

        # Initialize ChromaDB store
        collection_name = collection_name or self.config.vector_store.collection_name
        persist_directory = persist_directory or self.config.vector_store.persist_directory

        logger.debug(f"Initializing ChromaDB store: collection={collection_name}, persist_dir={persist_directory}")
        self.chromadb_store = ChromaDBStore(
            collection_name=collection_name,
            persist_directory=persist_directory
        )
        logger.info(f"ChromaDB store initialized with collection '{collection_name}'")

        # Initialize PDF extractor
        logger.debug("Initializing PDF extractor")
        self.pdf_extractor = PDFExtractor()

        # Initialize text chunker
        logger.debug(f"Initializing text chunker with strategy: {self.config.text_chunking.strategy}")
        self.text_chunker = TextChunker(config=self.config.text_chunking)
        logger.trace(f"Chunker config: chunk_size={self.config.text_chunking.chunk_size}, "
                    f"overlap={self.config.text_chunking.chunk_overlap}")

        # Initialize document embedder
        logger.debug("Initializing document embedder")
        self.embedder = DocumentEmbedder(
            client=llm_client,
            config=self.config.llm.embedding
        )
        logger.trace(f"Embedder using model: {self.config.llm.embedding.model}")

        logger.info("StorageEngine initialized successfully")

    async def process_pdf(
        self,
        pdf_path: Union[str, Path],
        metadata: Optional[Dict[str, Any]] = None,
        chunk_documents: bool = True,
        generate_embeddings: bool = True
    ) -> List[str]:
        """
        Process a PDF file and store it in ChromaDB.

        Args:
            pdf_path: Path to the PDF file
            metadata: Additional metadata to include
            chunk_documents: Whether to chunk the document
            generate_embeddings: Whether to generate embeddings

        Returns:
            List of document IDs that were stored
        """
        pdf_path = Path(pdf_path)
        logger.info(f"Starting PDF processing: {pdf_path}")
        logger.debug(f"Processing options: chunk={chunk_documents}, embeddings={generate_embeddings}")

        try:
            # Extract content from PDF
            logger.debug(f"Extracting content from PDF: {pdf_path}")
            document = self.pdf_extractor.extract_from_file(pdf_path)
            logger.info(f"Extracted document from {pdf_path.name}: {len(document.content)} chars")
            logger.trace(f"Extracted metadata: {document.metadata}")

            # Add custom metadata if provided
            if metadata:
                logger.debug(f"Adding custom metadata: {list(metadata.keys())}")
                document.metadata.update(metadata)

            # Process based on chunking preference
            if chunk_documents:
                logger.info(f"Chunking document into smaller pieces")
                documents = self.text_chunker.chunk_document(
                    document,
                    preserve_metadata=True,
                    add_chunk_metadata=True
                )
                logger.info(f"Created {len(documents)} chunks from document")

                # Log chunk statistics
                if documents:
                    chunk_sizes = [len(doc.content) for doc in documents]
                    logger.debug(f"Chunk statistics - Min: {min(chunk_sizes)}, "
                               f"Max: {max(chunk_sizes)}, "
                               f"Avg: {sum(chunk_sizes)/len(chunk_sizes):.1f} chars")
            else:
                logger.debug("Skipping chunking, using full document")
                documents = [document]

            # Generate embeddings if requested
            if generate_embeddings:
                logger.info(f"Generating embeddings for {len(documents)} documents")
                logger.trace(f"Using embedding model: {self.config.llm.embedding.model}")

                try:
                    documents = await self.embedder.embed_documents(documents)

                    # Verify embeddings were generated
                    embedded_count = sum(1 for doc in documents if doc.embedding is not None)
                    logger.info(f"Generated embeddings for {embedded_count}/{len(documents)} documents")

                    if embedded_count < len(documents):
                        missing_ids = [doc.id for doc in documents if doc.embedding is None]
                        logger.warning(f"Documents without embeddings: {missing_ids[:5]}...")

                except Exception as e:
                    logger.error(f"Failed to generate embeddings: {e}")
                    logger.debug(f"Error type: {type(e).__name__}")
                    raise
            else:
                logger.debug("Skipping embedding generation")

            # Store documents in ChromaDB
            logger.info(f"Storing {len(documents)} documents in ChromaDB")
            document_ids = self.chromadb_store.insert(documents)
            logger.info(f"Successfully stored {len(document_ids)} documents")
            logger.trace(f"Document IDs: {document_ids[:5]}..." if len(document_ids) > 5 else f"Document IDs: {document_ids}")

            return document_ids

        except Exception as e:
            logger.error(f"Failed to process PDF {pdf_path}: {e}", exc_info=True)
            raise

    async def process_pdf_batch(
        self,
        pdf_paths: List[Union[str, Path]],
        metadata: Optional[Dict[str, Any]] = None,
        chunk_documents: bool = True,
        generate_embeddings: bool = True
    ) -> Dict[str, List[str]]:
        """
        Process multiple PDF files in batch.

        Args:
            pdf_paths: List of paths to PDF files
            metadata: Additional metadata to include for all documents
            chunk_documents: Whether to chunk the documents
            generate_embeddings: Whether to generate embeddings

        Returns:
            Dictionary mapping PDF paths to their document IDs
        """
        logger.info(f"Starting batch processing of {len(pdf_paths)} PDF files")
        logger.debug(f"Batch processing options: chunk={chunk_documents}, embeddings={generate_embeddings}")

        results = {}
        all_documents = []
        pdf_to_docs_map = {}

        # Extract and chunk all PDFs first
        for pdf_path in pdf_paths:
            pdf_path = Path(pdf_path)
            logger.debug(f"Processing PDF {pdf_paths.index(pdf_path) + 1}/{len(pdf_paths)}: {pdf_path.name}")

            try:
                # Extract content
                logger.trace(f"Extracting content from: {pdf_path}")
                document = self.pdf_extractor.extract_from_file(pdf_path)

                # Add custom metadata
                if metadata:
                    document.metadata.update(metadata)

                # Add source file to metadata
                document.metadata['source_file'] = str(pdf_path)
                logger.trace(f"Document metadata updated with source: {pdf_path}")

                # Chunk if requested
                if chunk_documents:
                    logger.trace(f"Chunking document from {pdf_path.name}")
                    documents = self.text_chunker.chunk_document(
                        document,
                        preserve_metadata=True,
                        add_chunk_metadata=True
                    )
                    logger.debug(f"Created {len(documents)} chunks from {pdf_path.name}")
                else:
                    documents = [document]

                pdf_to_docs_map[str(pdf_path)] = documents
                all_documents.extend(documents)

            except Exception as e:
                logger.error(f"Failed to process {pdf_path}: {e}")
                logger.debug(f"Error type: {type(e).__name__}")
                results[str(pdf_path)] = []
                continue

        logger.info(f"Extracted and chunked {len(all_documents)} documents from {len(pdf_paths)} PDFs")

        # Generate embeddings for all documents at once if requested
        if generate_embeddings and all_documents:
            logger.info(f"Generating embeddings for {len(all_documents)} documents in batch")

            try:
                all_documents = await self.embedder.embed_documents(all_documents)

                # Log embedding statistics
                embedded_count = sum(1 for doc in all_documents if doc.embedding is not None)
                logger.info(f"Successfully generated {embedded_count}/{len(all_documents)} embeddings")

                if embedded_count < len(all_documents):
                    logger.warning(f"Some documents failed to get embeddings: "
                                 f"{len(all_documents) - embedded_count} failures")

            except Exception as e:
                logger.error(f"Failed to generate embeddings in batch: {e}")
                logger.debug(f"Error type: {type(e).__name__}")
                raise

        # Store all documents in ChromaDB
        if all_documents:
            logger.info(f"Storing {len(all_documents)} documents in ChromaDB")

            try:
                document_ids = self.chromadb_store.insert(all_documents)
                logger.info(f"Successfully stored {len(document_ids)} documents in ChromaDB")

                # Map document IDs back to their source PDFs
                doc_id_index = 0
                for pdf_path, docs in pdf_to_docs_map.items():
                    doc_count = len(docs)
                    results[pdf_path] = document_ids[doc_id_index:doc_id_index + doc_count]
                    doc_id_index += doc_count
                    logger.trace(f"Mapped {doc_count} document IDs to {Path(pdf_path).name}")

            except Exception as e:
                logger.error(f"Failed to store documents in ChromaDB: {e}")
                logger.debug(f"Error type: {type(e).__name__}")
                raise

        # Log summary
        successful_pdfs = sum(1 for ids in results.values() if ids)
        logger.info(f"Batch processing complete: {successful_pdfs}/{len(pdf_paths)} PDFs processed successfully")

        return results

    # Implement DataRepository interface methods by delegating to ChromaDB store

    def insert(self, documents: Union[Document, List[Document]]) -> List[str]:
        """Insert one or more documents into the collection."""
        logger.debug(f"Inserting documents via StorageEngine")

        if isinstance(documents, Document):
            documents = [documents]

        # Log warning if documents don't have embeddings
        no_embedding_count = sum(1 for doc in documents if doc.embedding is None)
        if no_embedding_count > 0:
            logger.warning(f"{no_embedding_count}/{len(documents)} documents have no embeddings")
            logger.info("Consider using process_pdf() or generating embeddings before insertion")

        return self.chromadb_store.insert(documents)

    def update(self, document_id: str, document: Document) -> bool:
        """Update a document by its ID."""
        logger.debug(f"Updating document {document_id} via StorageEngine")

        if document.embedding is None:
            logger.warning(f"Document {document_id} has no embedding")

        return self.chromadb_store.update(document_id, document)

    def delete(self, document_ids: Union[str, List[str]]) -> bool:
        """Delete one or more documents by their IDs."""
        logger.debug(f"Deleting documents via StorageEngine")
        return self.chromadb_store.delete(document_ids)

    def get(self, document_id: str) -> Optional[Document]:
        """Retrieve a document by its ID."""
        logger.debug(f"Retrieving document {document_id} via StorageEngine")
        return self.chromadb_store.get(document_id)

    def get_many(self, document_ids: List[str]) -> List[Document]:
        """Retrieve multiple documents by their IDs."""
        logger.debug(f"Retrieving {len(document_ids)} documents via StorageEngine")
        return self.chromadb_store.get_many(document_ids)

    def search(
        self,
        query_text: Optional[str] = None,
        query_embedding: Optional[List[float]] = None,
        n_results: int = 10,
        where: Optional[Dict[str, Any]] = None,
        where_document: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """Search for documents using text or embedding similarity."""
        logger.debug(f"Searching documents via StorageEngine (n_results={n_results})")
        logger.trace(f"Search parameters: has_text={query_text is not None}, "
                    f"has_embedding={query_embedding is not None}, "
                    f"has_filter={where is not None}")

        results = self.chromadb_store.search(
            query_text=query_text,
            query_embedding=query_embedding,
            n_results=n_results,
            where=where,
            where_document=where_document
        )

        logger.info(f"Search returned {len(results)} results")
        return results

    def list_all(self, limit: Optional[int] = None, offset: int = 0) -> List[Document]:
        """List all documents in the collection."""
        logger.debug(f"Listing all documents via StorageEngine (limit={limit}, offset={offset})")
        return self.chromadb_store.list_all(limit=limit, offset=offset)

    def count(self) -> int:
        """Get the total count of documents in the collection."""
        logger.debug("Getting document count via StorageEngine")
        count = self.chromadb_store.count()
        logger.info(f"Collection contains {count} documents")
        return count

    def clear(self) -> bool:
        """Clear all documents from the collection."""
        logger.warning("Clearing all documents from collection via StorageEngine")
        return self.chromadb_store.clear()

    # Additional convenience methods

    def upsert(self, documents: Union[Document, List[Document]]) -> List[str]:
        """Insert or update documents."""
        logger.debug("Upserting documents via StorageEngine")
        return self.chromadb_store.upsert(documents)

    def search_by_metadata(
        self,
        metadata_filter: Dict[str, Any],
        n_results: int = 10
    ) -> List[Document]:
        """Search documents by metadata filters."""
        logger.debug(f"Searching by metadata via StorageEngine: {list(metadata_filter.keys())}")
        return self.chromadb_store.search_by_metadata(metadata_filter, n_results)

    def get_collection_info(self) -> Dict[str, Any]:
        """Get information about the collection."""
        logger.debug("Getting collection info via StorageEngine")
        info = self.chromadb_store.get_collection_info()
        logger.info(f"Collection '{info['name']}' has {info['count']} documents")
        return info

    async def reindex_documents(
        self,
        document_ids: Optional[List[str]] = None,
        regenerate_embeddings: bool = True
    ) -> int:
        """
        Reindex documents by regenerating their embeddings.

        Args:
            document_ids: Specific document IDs to reindex (None for all)
            regenerate_embeddings: Whether to regenerate embeddings

        Returns:
            Number of documents reindexed
        """
        logger.info(f"Starting document reindexing (regenerate_embeddings={regenerate_embeddings})")

        # Get documents to reindex
        if document_ids:
            logger.debug(f"Reindexing specific documents: {len(document_ids)} documents")
            documents = self.chromadb_store.get_many(document_ids)
        else:
            logger.debug("Reindexing all documents in collection")
            documents = self.chromadb_store.list_all()

        logger.info(f"Retrieved {len(documents)} documents for reindexing")

        if not documents:
            logger.warning("No documents found to reindex")
            return 0

        # Regenerate embeddings if requested
        if regenerate_embeddings:
            logger.info(f"Regenerating embeddings for {len(documents)} documents")

            try:
                documents = await self.embedder.update_embeddings(
                    documents,
                    force=True  # Force regeneration even if embeddings exist
                )

                embedded_count = sum(1 for doc in documents if doc.embedding is not None)
                logger.info(f"Successfully regenerated {embedded_count}/{len(documents)} embeddings")

            except Exception as e:
                logger.error(f"Failed to regenerate embeddings: {e}")
                logger.debug(f"Error type: {type(e).__name__}")
                raise

        # Update documents in store
        logger.info(f"Updating {len(documents)} documents in ChromaDB")
        updated_count = 0

        for doc in documents:
            if self.chromadb_store.update(doc.id, doc):
                updated_count += 1
            else:
                logger.warning(f"Failed to update document {doc.id}")

        logger.info(f"Reindexing complete: {updated_count}/{len(documents)} documents updated")
        return updated_count