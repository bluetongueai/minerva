"""Service layer for conversational RAG operations."""

from typing import Any, Dict, List, Optional, Tuple

from src.storage.chromadb_store import ChromaDBStore
from src.storage.embedder import DocumentEmbedder
from src.types.llm.client import LLMClient
from src.types.llm.message import Message
from src.config import AppConfig, CompletionConfig
from src.chat.models import (
    ConversationRequest,
    ConversationRole,
    SourceDocument,
)
from src.chat.context import ContextBuilder
from src.logger import get_logger

logger = get_logger(__name__)


class ConversationService:
    """Service for conversational RAG operations."""

    def __init__(
        self,
        store: ChromaDBStore,
        llm_client: LLMClient,
        embedder: DocumentEmbedder,
        config: AppConfig
    ):
        self.store = store
        self.llm_client = llm_client
        self.embedder = embedder
        self.config = config
        self.context_builder = ContextBuilder()

    async def _retrieve_context(
        self,
        query: str,
        max_documents: int = 5,
        metadata_filter: Optional[Dict[str, Any]] = None
    ) -> List[SourceDocument]:
        """Retrieve relevant documents for context."""
        logger.debug(f"Retrieving context for query: {query[:100]}")

        # Search for relevant documents
        search_results = self.store.search(
            query_text=query,
            n_results=max_documents,
            where=metadata_filter
        )

        sources = []
        for result in search_results:
            sources.append(SourceDocument(
                document_id=result.document.id,
                content_snippet=result.document.content[:500],
                metadata=result.document.metadata,
                relevance_score=result.score
            ))

        logger.debug(f"Retrieved {len(sources)} source documents")
        return sources

    def _build_context_window(
        self,
        sources: List[SourceDocument],
        max_tokens: int,
        model: str = "gpt-3.5-turbo"
    ) -> str:
        """Build context window with token budget."""
        logger.debug(f"Building context window with max {max_tokens} tokens")

        # Use context builder for token management
        self.context_builder.model = model

        context_parts = []
        current_tokens = 0

        for i, source in enumerate(sources):
            # Create source entry
            source_text = f"[Source {i+1}]\n"
            if source.metadata.get("title"):
                source_text += f"Title: {source.metadata['title']}\n"
            if source.metadata.get("arxiv_id"):
                source_text += f"ArXiv: {source.metadata['arxiv_id']}\n"
            source_text += f"Content: {source.content_snippet}\n---\n"

            # Check token budget
            tokens = self.context_builder.count_tokens(source_text)
            if current_tokens + tokens > max_tokens:
                break

            context_parts.append(source_text)
            current_tokens += tokens

        context = "\n".join(context_parts)
        logger.info(f"Built context with {current_tokens} tokens from {len(context_parts)} sources")
        return context

    async def chat_with_index(
        self,
        request: ConversationRequest,
        metadata_filter: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, List[SourceDocument], Dict[str, Any]]:
        """Chat with the entire index or filtered subset."""
        logger.info("Starting chat with index")

        # Get last user message for retrieval
        user_messages = [m for m in request.messages if m.role == ConversationRole.USER]
        if not user_messages:
            raise ValueError("No user messages in conversation")

        last_query = user_messages[-1].content

        # Retrieve relevant context
        sources = await self._retrieve_context(
            query=last_query,
            max_documents=request.max_context_documents,
            metadata_filter=metadata_filter
        )

        # Build context window
        model = request.model or self.config.llm.completion.model
        context = self._build_context_window(
            sources=sources,
            max_tokens=request.max_context_tokens,
            model=model
        )

        # Prepare messages for LLM
        llm_messages = []

        # System message with context
        system_prompt = f"""You are a helpful AI assistant with access to a knowledge base of academic papers and documents.

Use the following context from the knowledge base to answer questions. If the context doesn't contain relevant information, say so.

Context from knowledge base:
{context}

Always cite the source number [Source N] when using information from the context."""

        llm_messages.append(Message(role="system", content=system_prompt))

        # Add conversation history
        for msg in request.messages:
            llm_messages.append(Message(
                role=msg.role.value,
                content=msg.content
            ))

        # Call LLM
        completion_config = CompletionConfig(
            model=model,
            temperature=request.temperature,
            max_tokens=self.config.llm.completion.max_tokens
        )

        response = await self.llm_client.complete(llm_messages, completion_config)

        # Prepare token usage stats
        token_stats = {
            "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
            "completion_tokens": response.usage.completion_tokens if response.usage else 0,
            "total_tokens": response.usage.total_tokens if response.usage else 0,
            "context_tokens": self.context_builder.count_tokens(context)
        }

        logger.info(f"Chat completed. Tokens used: {token_stats['total_tokens']}")
        return response.content, sources if request.include_sources else [], token_stats

    async def chat_with_paper(
        self,
        arxiv_id: str,
        request: ConversationRequest
    ) -> Tuple[str, List[SourceDocument], Dict[str, Any]]:
        """Chat about a specific paper."""
        logger.info(f"Starting chat with paper: {arxiv_id}")

        # Filter to specific paper
        metadata_filter = {"arxiv_id": arxiv_id}
        return await self.chat_with_index(request, metadata_filter)

    async def chat_with_streaming(
        self,
        request: ConversationRequest,
        metadata_filter: Optional[Dict[str, Any]] = None
    ):
        """Chat with streaming response support."""
        logger.info("Starting streaming chat")

        # Get last user message for retrieval
        user_messages = [m for m in request.messages if m.role == ConversationRole.USER]
        if not user_messages:
            raise ValueError("No user messages in conversation")

        last_query = user_messages[-1].content

        # Retrieve relevant context
        sources = await self._retrieve_context(
            query=last_query,
            max_documents=request.max_context_documents,
            metadata_filter=metadata_filter
        )

        # Build context window
        model = request.model or self.config.llm.completion.model
        context = self._build_context_window(
            sources=sources,
            max_tokens=request.max_context_tokens,
            model=model
        )

        # Prepare messages for LLM
        llm_messages = []

        # System message with context
        system_prompt = f"""You are a helpful AI assistant with access to a knowledge base of academic papers and documents.

Use the following context from the knowledge base to answer questions. If the context doesn't contain relevant information, say so.

Context from knowledge base:
{context}

Always cite the source number [Source N] when using information from the context."""

        llm_messages.append(Message(role="system", content=system_prompt))

        # Add conversation history
        for msg in request.messages:
            llm_messages.append(Message(
                role=msg.role.value,
                content=msg.content
            ))

        # Call LLM with streaming
        completion_config = CompletionConfig(
            model=model,
            temperature=request.temperature,
            max_tokens=self.config.llm.completion.max_tokens,
            stream=True
        )

        # Stream response chunks
        async for chunk in self.llm_client.stream(llm_messages, completion_config):
            yield {
                "delta": chunk.content,
                "finished": False
            }

        # Send final chunk with sources and token stats
        yield {
            "delta": "",
            "finished": True,
            "sources": sources if request.include_sources else None,
            "tokens_used": {
                "context_tokens": self.context_builder.count_tokens(context)
            }
        }