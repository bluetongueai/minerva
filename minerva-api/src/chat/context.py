"""Context building utilities for conversational RAG."""

from typing import List, Tuple
import tiktoken

from src.types.document import Document
from src.logger import get_logger

logger = get_logger(__name__)


class ContextBuilder:
    """Builder for token-budgeted context windows."""

    def __init__(self, model: str = "gpt-3.5-turbo"):
        self.model = model
        self.tokenizer = self._get_tokenizer()

    def _get_tokenizer(self):
        """Get tokenizer for model."""
        try:
            return tiktoken.encoding_for_model(self.model)
        except:
            return tiktoken.get_encoding("cl100k_base")

    def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        return len(self.tokenizer.encode(text))

    def build_context(
        self,
        documents: List[Document],
        max_tokens: int,
        include_metadata: bool = True
    ) -> Tuple[str, List[str]]:
        """Build context from documents within token budget.

        Args:
            documents: List of documents to include in context
            max_tokens: Maximum token budget for context
            include_metadata: Whether to include document metadata

        Returns:
            Tuple of (context_string, list_of_included_doc_ids)
        """
        context_parts = []
        doc_ids = []
        current_tokens = 0

        for doc in documents:
            # Format document
            doc_text = ""
            if include_metadata and doc.metadata.get("title"):
                doc_text += f"Title: {doc.metadata['title']}\n"
            doc_text += f"{doc.content}\n---\n"

            # Check budget
            tokens = self.count_tokens(doc_text)
            if current_tokens + tokens > max_tokens:
                break

            context_parts.append(doc_text)
            doc_ids.append(doc.id)
            current_tokens += tokens

        logger.debug(f"Built context with {current_tokens} tokens from {len(doc_ids)} documents")
        return "\n".join(context_parts), doc_ids

    def build_qa_context(
        self,
        documents: List[Document],
        max_tokens: int,
        question: str = None
    ) -> str:
        """Build context optimized for Q&A with optional question awareness.

        Args:
            documents: List of documents to include
            max_tokens: Maximum token budget
            question: Optional question to prioritize relevant content

        Returns:
            Formatted context string for Q&A
        """
        # Reserve tokens for question if provided
        reserved_tokens = 0
        if question:
            reserved_tokens = self.count_tokens(question) + 50  # Buffer for formatting

        available_tokens = max_tokens - reserved_tokens

        context_parts = []
        current_tokens = 0

        for i, doc in enumerate(documents):
            # Format for Q&A
            doc_text = f"Document {i+1}:\n"

            # Add metadata if available
            if doc.metadata.get("title"):
                doc_text += f"Title: {doc.metadata['title']}\n"
            if doc.metadata.get("authors"):
                doc_text += f"Authors: {', '.join(doc.metadata['authors'])}\n"
            if doc.metadata.get("year"):
                doc_text += f"Year: {doc.metadata['year']}\n"

            # Add content
            doc_text += f"Content:\n{doc.content}\n\n"

            # Check budget
            tokens = self.count_tokens(doc_text)
            if current_tokens + tokens > available_tokens:
                # Try to include partial content if this is the first document
                if i == 0:
                    remaining_tokens = available_tokens - current_tokens
                    if remaining_tokens > 100:  # Only include if meaningful amount
                        truncated = self._truncate_to_tokens(doc.content, remaining_tokens - 50)
                        doc_text = f"Document {i+1} (truncated):\n{truncated}\n\n"
                        context_parts.append(doc_text)
                break

            context_parts.append(doc_text)
            current_tokens += tokens

        context = "".join(context_parts)

        if question:
            context = f"Question: {question}\n\nRelevant Documents:\n{context}"

        logger.debug(f"Built Q&A context with {self.count_tokens(context)} tokens")
        return context

    def build_conversation_context(
        self,
        documents: List[Document],
        max_tokens: int,
        conversation_history: List[Tuple[str, str]] = None
    ) -> str:
        """Build context for conversational interaction.

        Args:
            documents: List of documents to include
            max_tokens: Maximum token budget
            conversation_history: Optional list of (role, content) tuples

        Returns:
            Formatted context string for conversation
        """
        # Reserve tokens for conversation history
        reserved_tokens = 0
        if conversation_history:
            history_text = "\n".join([f"{role}: {content}" for role, content in conversation_history])
            reserved_tokens = self.count_tokens(history_text) + 100  # Buffer

        available_tokens = max_tokens - reserved_tokens

        # Build document context
        context, doc_ids = self.build_context(documents, available_tokens, include_metadata=True)

        # Format for conversation
        formatted_context = f"Knowledge Base Context:\n{context}"

        if conversation_history:
            history_text = "\n".join([f"{role}: {content}" for role, content in conversation_history[-5:]])  # Last 5 exchanges
            formatted_context = f"Conversation History:\n{history_text}\n\n{formatted_context}"

        logger.debug(f"Built conversation context with {self.count_tokens(formatted_context)} tokens")
        return formatted_context

    def _truncate_to_tokens(self, text: str, max_tokens: int) -> str:
        """Truncate text to fit within token limit.

        Args:
            text: Text to truncate
            max_tokens: Maximum tokens allowed

        Returns:
            Truncated text
        """
        tokens = self.tokenizer.encode(text)
        if len(tokens) <= max_tokens:
            return text

        truncated_tokens = tokens[:max_tokens]
        return self.tokenizer.decode(truncated_tokens)

    def estimate_tokens(self, text: str) -> int:
        """Quick estimation of token count without encoding.

        Args:
            text: Text to estimate

        Returns:
            Estimated token count
        """
        # Rough estimate: 1 token ≈ 4 characters for English text
        return len(text) // 4

    def split_by_tokens(self, text: str, chunk_size: int, overlap: int = 0) -> List[str]:
        """Split text into chunks by token count.

        Args:
            text: Text to split
            chunk_size: Target size for each chunk in tokens
            overlap: Number of overlapping tokens between chunks

        Returns:
            List of text chunks
        """
        tokens = self.tokenizer.encode(text)
        chunks = []

        i = 0
        while i < len(tokens):
            chunk_tokens = tokens[i:i + chunk_size]
            chunk_text = self.tokenizer.decode(chunk_tokens)
            chunks.append(chunk_text)

            i += chunk_size - overlap
            if i >= len(tokens):
                break

        logger.debug(f"Split text into {len(chunks)} chunks of ~{chunk_size} tokens")
        return chunks