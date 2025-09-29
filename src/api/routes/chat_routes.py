from fastapi import APIRouter, Depends, HTTPException, status
from typing import Annotated, Optional
import time
from src.storage.chromadb_store import ChromaDBStore
from src.storage.arangodb_store import ArangoDBGraphStore
from src.storage.embedder import DocumentEmbedder
from src.types.llm.client import LLMClient
from src.config import AppConfig
from src.api.dependencies import get_chromadb_store, get_arangodb_store, get_llm_client, get_document_embedder, get_app_config, get_request_context, RequestContext
from src.chat.service import ConversationService
from src.chat.models import ConversationRequest, ConversationResponse, FilteredConversationRequest
from src.logger import get_logger

logger = get_logger(__name__)

# Create routers
chat_router = APIRouter(prefix="/api/chat", tags=["conversation"])

# Conversation endpoints
@chat_router.post("/", response_model=ConversationResponse)
async def chat_with_index(
    request: ConversationRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    context: Annotated[RequestContext, Depends(get_request_context)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)]
):
    """Chat with the entire document index."""
    start_time = time.time()
    logger.info(f"Chat with index - Request ID: {context.request_id}")

    service_init_start = time.time()
    service = ConversationService(store, llm_client, embedder, config, graph_store)
    service_init_time = time.time() - service_init_start
    logger.debug(f"ConversationService initialized in {service_init_time:.3f}s")

    try:
        chat_start = time.time()
        response, sources, tokens = await service.chat_with_index(request)
        chat_time = time.time() - chat_start

        total_time = time.time() - start_time
        logger.info(
            f"Chat completed in {total_time:.3f}s "
            f"(service_init={service_init_time:.3f}s, chat={chat_time:.3f}s, "
            f"tokens={tokens.get('total_tokens', 0)})"
        )

        return ConversationResponse(
            response=response,
            sources=sources if request.include_sources else None,
            model_used=request.model or config.llm.completion.model,
            tokens_used=tokens,
            context_size=tokens.get("context_tokens", 0)
        )
    except Exception as e:
        error_time = time.time() - start_time
        logger.opt(exception=True).error(
            "Chat failed after {:.3f}s: {}", error_time, repr(str(e))
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@chat_router.post("/filtered", response_model=ConversationResponse)
async def chat_with_filters(
    request: FilteredConversationRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)]
):
    """Chat with filtered subset of documents."""
    start_time = time.time()
    logger.info(f"Filtered chat started with filter: {request.metadata_filter}")

    service = ConversationService(store, llm_client, embedder, config, graph_store)

    try:
        chat_start = time.time()
        response, sources, tokens = await service.chat_with_index(
            request,
            metadata_filter=request.metadata_filter
        )
        chat_time = time.time() - chat_start
        total_time = time.time() - start_time

        logger.info(
            f"Filtered chat completed in {total_time:.3f}s "
            f"(chat={chat_time:.3f}s, tokens={tokens.get('total_tokens', 0)})"
        )

        return ConversationResponse(
            response=response,
            sources=sources if request.include_sources else None,
            model_used=request.model or config.llm.completion.model,
            tokens_used=tokens,
            context_size=tokens.get("context_tokens", 0)
        )
    except Exception as e:
        error_time = time.time() - start_time
        logger.opt(exception=True).error(
            "Filtered chat failed after {:.3f}s: {}", error_time, repr(str(e))
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@chat_router.post("/paper/{arxiv_id}", response_model=ConversationResponse)
async def chat_with_paper(
    arxiv_id: str,
    request: ConversationRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    graph_store: Annotated[Optional[ArangoDBGraphStore], Depends(get_arangodb_store)]
):
    """Chat about a specific paper."""
    start_time = time.time()
    logger.info(f"Paper chat started for arxiv_id: {arxiv_id}")

    service = ConversationService(store, llm_client, embedder, config, graph_store)

    try:
        chat_start = time.time()
        response, sources, tokens = await service.chat_with_paper(arxiv_id, request)
        chat_time = time.time() - chat_start
        total_time = time.time() - start_time

        logger.info(
            f"Paper chat completed in {total_time:.3f}s "
            f"(chat={chat_time:.3f}s, tokens={tokens.get('total_tokens', 0)})"
        )

        return ConversationResponse(
            response=response,
            sources=sources if request.include_sources else None,
            model_used=request.model or config.llm.completion.model,
            tokens_used=tokens,
            context_size=tokens.get("context_tokens", 0)
        )
    except Exception as e:
        error_time = time.time() - start_time
        logger.opt(exception=True).error(
            "Paper chat failed after {:.3f}s: {}", error_time, repr(str(e))
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
