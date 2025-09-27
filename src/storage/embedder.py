"""Document embedder that uses an injected LLM client to generate embeddings."""

from typing import List, Optional
from src.types.document import Document
from src.types.llm.client import LLMClient
from src.config import EmbeddingConfig
from src.logger import get_logger

logger = get_logger(__name__)


class DocumentEmbedder:
    """Embedder that generates embeddings for documents using an LLM client."""

    def __init__(self, client: LLMClient, config: Optional[EmbeddingConfig] = None):
        """
        Initialize the document embedder.

        Args:
            client: The LLM client to use for generating embeddings
            config: Optional embedding configuration
        """
        self.client = client
        self.config = config or EmbeddingConfig()

        logger.info(f"Initialized DocumentEmbedder with model: {self.config.model}")
        logger.debug(f"Embedding config - Batch size: {self.config.batch_size}, Dimensions: {self.config.dimensions}")
        logger.trace(f"Using client provider: {self.client.get_provider().value}")

    async def embed_documents(self, documents: List[Document]) -> List[Document]:
        """
        Generate embeddings for a list of documents.

        Updates each document's embedding field and returns the updated documents.

        Args:
            documents: List of documents to generate embeddings for

        Returns:
            List of documents with embeddings filled in
        """
        if not documents:
            logger.warning("No documents provided for embedding")
            return documents

        logger.info(f"Starting embedding generation for {len(documents)} documents")
        logger.debug(f"Processing in batches of {self.config.batch_size}")

        try:
            # Extract content from all documents
            texts = []
            valid_indices = []

            for i, doc in enumerate(documents):
                if doc.content:
                    texts.append(doc.content)
                    valid_indices.append(i)
                    logger.trace(f"Document {doc.id}: content length {len(doc.content)}")
                else:
                    logger.warning(f"Document {doc.id} has no content, skipping embedding")

            if not texts:
                logger.warning("No documents with content found for embedding")
                return documents

            logger.info(f"Generating embeddings for {len(texts)} documents with content")

            # Generate embeddings using the client
            embedding_response = await self.client.embed(texts, self.config)

            logger.info(f"Successfully generated {len(embedding_response.embeddings)} embeddings")

            if embedding_response.usage:
                logger.debug(f"Embedding token usage - Prompt: {embedding_response.usage.get('prompt_tokens', 0)}, "
                           f"Total: {embedding_response.usage.get('total_tokens', 0)}")

            # Update documents with embeddings
            for idx, doc_idx in enumerate(valid_indices):
                if idx < len(embedding_response.embeddings):
                    documents[doc_idx].embedding = embedding_response.embeddings[idx]
                    logger.trace(f"Document {documents[doc_idx].id}: assigned embedding with dimension {len(documents[doc_idx].embedding)}")
                else:
                    logger.error(f"Missing embedding for document index {doc_idx}, document ID: {documents[doc_idx].id}")

            # Log summary
            embedded_count = sum(1 for doc in documents if doc.embedding is not None)
            logger.info(f"Embedding generation complete. {embedded_count}/{len(documents)} documents have embeddings")

            if embedded_count < len(documents):
                missing_ids = [doc.id for doc in documents if doc.embedding is None]
                logger.warning(f"Documents without embeddings: {missing_ids}")

            return documents

        except Exception as e:
            logger.error(f"Failed to generate embeddings: {str(e)}")
            logger.debug(f"Error type: {type(e).__name__}")
            raise

    async def embed_single(self, document: Document) -> Document:
        """
        Generate embedding for a single document.

        Args:
            document: Document to generate embedding for

        Returns:
            Document with embedding filled in
        """
        logger.debug(f"Generating embedding for single document {document.id}")

        if not document.content:
            logger.warning(f"Document {document.id} has no content, cannot generate embedding")
            return document

        logger.trace(f"Document {document.id}: content length {len(document.content)}")

        try:
            # Generate embedding
            embedding_response = await self.client.embed(document.content, self.config)

            if embedding_response.embeddings and len(embedding_response.embeddings) > 0:
                document.embedding = embedding_response.embeddings[0]
                logger.info(f"Successfully generated embedding for document {document.id} with dimension {len(document.embedding)}")

                if embedding_response.usage:
                    logger.debug(f"Token usage - Prompt: {embedding_response.usage.get('prompt_tokens', 0)}, "
                               f"Total: {embedding_response.usage.get('total_tokens', 0)}")
            else:
                logger.error(f"No embedding returned for document {document.id}")

            return document

        except Exception as e:
            logger.error(f"Failed to generate embedding for document {document.id}: {str(e)}")
            logger.debug(f"Error type: {type(e).__name__}")
            raise

    async def update_embeddings(self, documents: List[Document], force: bool = False) -> List[Document]:
        """
        Update embeddings for documents that don't have them or force regeneration.

        Args:
            documents: List of documents to process
            force: If True, regenerate embeddings even if they exist

        Returns:
            List of documents with updated embeddings
        """
        logger.info(f"Updating embeddings for {len(documents)} documents (force={force})")

        # Filter documents that need embeddings
        docs_to_embed = []
        for doc in documents:
            if force or doc.embedding is None:
                if doc.content:
                    docs_to_embed.append(doc)
                    logger.trace(f"Document {doc.id} marked for embedding (has_embedding={doc.embedding is not None})")
                else:
                    logger.debug(f"Document {doc.id} skipped - no content")
            else:
                logger.trace(f"Document {doc.id} already has embedding, skipping")

        if not docs_to_embed:
            logger.info("No documents need embedding updates")
            return documents

        logger.info(f"Updating embeddings for {len(docs_to_embed)} documents")

        # Generate embeddings for filtered documents
        await self.embed_documents(docs_to_embed)

        # Update the original documents list
        doc_map = {doc.id: doc for doc in docs_to_embed}
        for i, doc in enumerate(documents):
            if doc.id in doc_map:
                documents[i] = doc_map[doc.id]
                logger.trace(f"Updated document {doc.id} with new embedding")

        logger.info(f"Embedding update complete. {len(docs_to_embed)} documents updated")
        return documents