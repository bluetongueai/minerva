from .document_routes import document_router
from .chat_routes import chat_router
from .health_routes import health_router

routers = [health_router, document_router, chat_router]

__all__ = [
    "document_router",
    "health_router",
    "chat_router",
    "routers",
]
