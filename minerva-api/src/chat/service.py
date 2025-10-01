"""Service layer for conversational RAG operations."""

import json
import time
from typing import Any, Dict, List, Optional, Tuple

from src.storage.chromadb_store import ChromaDBStore
from src.storage.embedder import DocumentEmbedder
from src.search.hybrid_search import HybridSearchService
from src.types.llm.client import LLMClient
from src.types.llm.message import Message, ToolCall
from src.config import AppConfig, CompletionConfig
from src.chat.prompt import Prompt
from src.chat.models import (
    ConversationRequest,
    ConversationRole,
    SourceDocument,
)
from src.chat.context import ContextBuilder
from src.tools.tool_registry import ToolRegistry
from src.logger import get_logger

logger = get_logger(__name__)


class ConversationService:
    """Service for conversational RAG operations."""

    def __init__(
        self,
        store: ChromaDBStore,
        llm_client: LLMClient,
        embedder: DocumentEmbedder,
        config: AppConfig,
        graph_store=None
    ):
        self.store = store
        self.llm_client = llm_client
        self.embedder = embedder
        self.config = config
        self.graph_store = graph_store
        self.context_builder = ContextBuilder()
        self.base_prompt = Prompt.load("src/prompts/base_prompt.txt")

        # Initialize hybrid search service with config
        hybrid_config = config.hybrid_search
        self.hybrid_search = HybridSearchService(
            vector_store=store,
            embedder=embedder,
            graph_store=graph_store if hybrid_config.enabled else None,
            llm_client=llm_client,  # For query expansion
            default_n_results=hybrid_config.default_n_results,
            fusion_method=hybrid_config.fusion_method,
            enable_query_expansion=hybrid_config.query_expansion_enabled
        )
        logger.info(
            f"Initialized HybridSearchService for context retrieval "
            f"(fusion_method={hybrid_config.fusion_method}, enabled={hybrid_config.enabled}, "
            f"query_expansion={hybrid_config.query_expansion_enabled})"
        )

        # Initialize tool registry if tools are enabled
        self.tool_registry = None
        if config.tools.enabled:
            # Initialize PDF storage for FetchPaperTool
            from src.storage.pdf_storage import PDFStorage
            from src.pipeline.default import create_default_pipeline

            pdf_storage = PDFStorage(base_path=config.arxiv.pdf_dir)

            # Create pipeline instance for tools
            pipeline = create_default_pipeline(llm_client, store)

            # Initialize tool registry with all dependencies
            self.tool_registry = ToolRegistry(
                repository=store,
                graph_store=graph_store,
                llm_client=llm_client,
                pdf_storage=pdf_storage,
                pipeline=pipeline,
                hybrid_search_service=self.hybrid_search
            )
            logger.info(f"Tools enabled. Registered {len(self.tool_registry)} tools")
            if graph_store:
                logger.info("Graph store available, graph tools are enabled")

    async def _retrieve_context(
        self,
        query: str,
        max_documents: int = 5,
        metadata_filter: Optional[Dict[str, Any]] = None,
        focus_document_id: Optional[str] = None
    ) -> List[SourceDocument]:
        """
        Retrieve relevant documents for context using intelligent hybrid search.

        Uses HybridSearchService to automatically classify queries and fuse
        results from vector similarity and knowledge graph retrieval.

        Args:
            query: Search query
            max_documents: Maximum number of documents to retrieve
            metadata_filter: Optional metadata filters
            focus_document_id: Optional document ID to boost in results (applies 1.3x multiplier)
        """
        start_time = time.time()
        logger.debug(f"Retrieving context for query: {query[:100]}")

        # Use hybrid search service for unified retrieval
        hybrid_results = await self.hybrid_search.search(
            query=query,
            n_results=max_documents,
            metadata_filter=metadata_filter,
            query_type=None  # Auto-classify
        )

        # Convert to SourceDocument format with optional focus boost
        sources = []
        for result in hybrid_results:
            relevance_score = result.score

            # Boost score for focus document's chunks
            if focus_document_id and result.document.metadata.get("parent_document_id") == focus_document_id:
                relevance_score *= 1.3
                logger.debug(f"Boosting chunk from focus document: {result.document.id[:8]}... (score: {result.score:.3f} → {relevance_score:.3f})")

            sources.append(SourceDocument(
                document_id=result.document.id,
                content_snippet=result.document.content,  # Use full content, not truncated
                metadata={
                    **result.document.metadata,
                    "search_source": result.source,
                    "vector_rank": result.vector_rank,
                    "graph_rank": result.graph_rank,
                },
                relevance_score=relevance_score
            ))

        # Re-sort by boosted scores
        if focus_document_id:
            sources.sort(key=lambda x: x.relevance_score, reverse=True)

        total_time = time.time() - start_time
        focus_msg = f" (focus boost on {focus_document_id[:8]}...)" if focus_document_id else ""
        logger.info(
            f"Hybrid context retrieval completed in {total_time:.3f}s: "
            f"{len(sources)} source documents (vector+graph fusion){focus_msg}"
        )
        return sources

    def _build_context_window(
        self,
        sources: List[SourceDocument],
        max_tokens: int,
        model: str = "gpt-4o-mini"
    ) -> str:
        """Build context window with token budget."""
        start_time = time.time()
        logger.debug(f"Building context window with max {max_tokens} tokens")

        # Use context builder for token management
        self.context_builder.model = model

        context_parts = []
        current_tokens = 0

        for i, source in enumerate(sources):
            # Create source entry
            source_text = f"[Source {i+1}]\n"
            # Include document ID for tool calling
            source_text += f"Document ID: {source.document_id}\n"

            # Include parent paper ID if this is a chunk
            if source.metadata.get("parent_document_id"):
                parent_id = source.metadata["parent_document_id"]
                source_text += f"Parent Paper ID: {parent_id}\n"

            if source.metadata.get("title"):
                source_text += f"Title: {source.metadata['title']}\n"
            if source.metadata.get("arxiv_id"):
                source_text += f"ArXiv: {source.metadata['arxiv_id']}\n"

            # Include references if available
            if source.metadata.get("references"):
                refs = source.metadata["references"]
                if isinstance(refs, list) and len(refs) > 0:
                    source_text += f"References ({len(refs)} total):\n"
                    for ref in refs:
                        if isinstance(ref, dict):
                            ref_line = f"  - {ref.get('title', 'Untitled')}"
                            if ref.get('authors'):
                                authors = ref['authors']
                                if isinstance(authors, list):
                                    ref_line += f" by {', '.join(authors[:3])}"
                                    if len(authors) > 3:
                                        ref_line += " et al."
                            if ref.get('year'):
                                ref_line += f" ({ref['year']})"
                            source_text += ref_line + "\n"

            source_text += f"Content: {source.content_snippet}\n---\n"

            # Check token budget
            tokens = self.context_builder.count_tokens(source_text)
            if current_tokens + tokens > max_tokens:
                break

            context_parts.append(source_text)
            current_tokens += tokens

        context = "\n".join(context_parts)
        build_time = time.time() - start_time
        logger.info(f"Built context in {build_time:.3f}s: {current_tokens} tokens from {len(context_parts)} sources")
        return context

    async def _execute_tool_calls(
        self,
        tool_calls: List[Dict[str, Any]]
    ) -> List[Message]:
        """Execute tool calls and return tool response messages."""
        start_time = time.time()
        tool_messages = []

        for tool_call in tool_calls:
            tool_name = tool_call["function"]["name"]
            tool_id = tool_call["id"]

            try:
                # Parse arguments
                arguments_str = tool_call["function"]["arguments"]
                if isinstance(arguments_str, str):
                    arguments = json.loads(arguments_str)
                else:
                    arguments = arguments_str

                logger.info(f"Executing tool: {tool_name} with args: {arguments}")

                # Execute tool via registry
                tool_exec_start = time.time()
                result = await self.tool_registry.execute_tool(tool_name, **arguments)
                tool_exec_time = time.time() - tool_exec_start

                # Format result
                if result.success:
                    content = json.dumps(result.data, default=str)
                    logger.info(f"Tool {tool_name} succeeded in {tool_exec_time:.3f}s: {content[:100]}...")
                else:
                    content = json.dumps({"error": result.error})
                    logger.warning(f"Tool {tool_name} failed after {tool_exec_time:.3f}s: {result.error}")

                # Create tool response message
                tool_messages.append(Message(
                    role="tool",
                    content=content,
                    tool_call_id=tool_id,
                    name=tool_name
                ))

            except Exception as e:
                logger.error(f"Error executing tool {tool_name}: {e}", exc_info=True)
                tool_messages.append(Message(
                    role="tool",
                    content=json.dumps({"error": str(e)}),
                    tool_call_id=tool_id,
                    name=tool_name
                ))

        total_time = time.time() - start_time
        logger.info(f"Executed {len(tool_calls)} tool calls in {total_time:.3f}s")
        return tool_messages

    async def _run_agent_loop(
        self,
        messages: List[Message],
        completion_config: CompletionConfig,
        max_iterations: Optional[int] = None
    ) -> Tuple[str, Dict[str, Any]]:
        """Run the agent loop with tool execution until completion."""
        if max_iterations is None:
            max_iterations = self.config.tools.max_iterations

        iteration = 0
        total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

        while iteration < max_iterations:
            iteration += 1
            logger.info(f"Agent loop iteration {iteration}/{max_iterations}")

            # Call LLM
            llm_start = time.time()
            response = await self.llm_client.complete(messages, completion_config)
            llm_time = time.time() - llm_start
            logger.debug(f"LLM completion took {llm_time:.3f}s")

            # Update token usage
            if response.usage:
                for key in total_usage:
                    total_usage[key] += response.usage.get(key, 0)

            # Check if there are tool calls
            if response.tool_calls and len(response.tool_calls) > 0:
                logger.info(f"Model requested {len(response.tool_calls)} tool calls")

                # Add assistant message with tool calls
                assistant_message = Message(
                    role="assistant",
                    content=response.content,
                    tool_calls=[ToolCall(**tc) for tc in response.tool_calls]
                )
                messages.append(assistant_message)

                # Execute tools
                tool_results = await self._execute_tool_calls(response.tool_calls)
                messages.extend(tool_results)

                # Continue loop
                continue

            # No tool calls - return final response
            logger.info(f"Agent loop completed after {iteration} iterations")
            return response.content or "", total_usage

        # Max iterations reached
        logger.warning(f"Agent loop reached max iterations ({max_iterations})")
        return response.content or "Maximum iterations reached", total_usage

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
            metadata_filter=metadata_filter,
            focus_document_id=request.focus_document_id
        )

        # Build context window
        model = request.model or self.config.llm.completion.model
        context = self._build_context_window(
            sources=sources,
            max_tokens=request.max_context_tokens,
            model=model
        )

        # Log the full context being injected
        logger.info("=" * 80)
        logger.info("CONTEXT INJECTED INTO LLM REQUEST:")
        logger.info("=" * 80)
        logger.info(context)
        logger.info("=" * 80)

        # Prepare messages for LLM
        llm_messages = []

        # Add focus document information to system prompt if present
        focus_doc_info = ""
        if request.focus_document_id:
            # Try to get the focus document title/metadata
            try:
                focus_doc = self.store.get(request.focus_document_id)
                if focus_doc:
                    focus_title = focus_doc.metadata.get("title", "Unknown Title")
                    focus_arxiv = focus_doc.metadata.get("arxiv_id", "")
                    focus_doc_info = f"""

IMPORTANT: The user is currently viewing a specific paper:
- Document ID: {request.focus_document_id}
- Title: {focus_title}
{f"- ArXiv ID: {focus_arxiv}" if focus_arxiv else ""}

When the user asks about "this paper", "the paper", or uses similar references without
naming a specific paper, they are referring to this document. You can use the get_document
tool with document_id="{request.focus_document_id}" to read the full content of this paper
if you need more information beyond what's in the auto-injected context above.
"""
            except Exception as e:
                logger.warning(f"Could not fetch focus document metadata: {e}")

        system_prompt = self.base_prompt.format(context=context) + focus_doc_info
        llm_messages.append(Message(role="system", content=system_prompt))

        # Add conversation history
        for msg in request.messages:
            llm_messages.append(Message(
                role=msg.role.value,
                content=msg.content
            ))

        # Prepare completion config
        completion_config = CompletionConfig(
            model=model,
            temperature=request.temperature,
            max_tokens=self.config.llm.completion.max_tokens
        )

        # Add tool schemas if tools are enabled
        if self.config.tools.enabled and self.tool_registry:
            completion_config.tools = self.tool_registry.get_tool_schemas()
            completion_config.tool_choice = "auto"
            logger.info(f"Tools enabled: {len(completion_config.tools)} tools available")

            # Run agent loop with tool execution
            response_content, token_stats = await self._run_agent_loop(
                llm_messages,
                completion_config
            )

            # Add context tokens to stats
            token_stats["context_tokens"] = self.context_builder.count_tokens(context)

            logger.info(f"Agent chat completed. Tokens used: {token_stats['total_tokens']}")
            return response_content, sources if request.include_sources else [], token_stats

        else:
            # Standard completion without tools
            response = await self.llm_client.complete(llm_messages, completion_config)

            # Prepare token usage stats
            token_stats = {
                "prompt_tokens": response.usage.get("prompt_tokens", 0) if response.usage else 0,
                "completion_tokens": response.usage.get("completion_tokens", 0) if response.usage else 0,
                "total_tokens": response.usage.get("total_tokens", 0) if response.usage else 0,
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
            metadata_filter=metadata_filter,
            focus_document_id=request.focus_document_id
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

        # Add focus document information to system prompt if present
        focus_doc_info = ""
        if request.focus_document_id:
            # Try to get the focus document title/metadata
            try:
                focus_doc = self.store.get(request.focus_document_id)
                if focus_doc:
                    focus_title = focus_doc.metadata.get("title", "Unknown Title")
                    focus_arxiv = focus_doc.metadata.get("arxiv_id", "")
                    focus_doc_info = f"""

IMPORTANT: The user is currently viewing a specific paper:
- Document ID: {request.focus_document_id}
- Title: {focus_title}
{f"- ArXiv ID: {focus_arxiv}" if focus_arxiv else ""}

When the user asks about "this paper", "the paper", or uses similar references without
naming a specific paper, they are referring to this document. You can use the get_document
tool with document_id="{request.focus_document_id}" to read the full content of this paper
if you need more information beyond what's in the auto-injected context above.
"""
            except Exception as e:
                logger.warning(f"Could not fetch focus document metadata: {e}")

        llm_messages.append(Message(role="system", content=self.base_prompt.format(context=context) + focus_doc_info))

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
