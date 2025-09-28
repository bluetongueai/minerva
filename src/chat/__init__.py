"""Chat module for conversational RAG operations."""

from src.chat.service import ConversationService
from src.chat.context import ContextBuilder
from src.chat.models import (
    ConversationRole,
    ConversationMessage,
    ConversationRequest,
    FilteredConversationRequest,
    PaperConversationRequest,
    SourceDocument,
    ConversationResponse,
    StreamingConversationChunk,
)

__all__ = [
    "ConversationService",
    "ContextBuilder",
    "ConversationRole",
    "ConversationMessage",
    "ConversationRequest",
    "FilteredConversationRequest",
    "PaperConversationRequest",
    "SourceDocument",
    "ConversationResponse",
    "StreamingConversationChunk",
]