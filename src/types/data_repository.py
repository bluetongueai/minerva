from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Union
from src.types.document import Document
from src.types.search_result import SearchResult


class DataRepository(ABC):
    """Abstract repository interface for ChromaDB operations."""

    @abstractmethod
    def insert(self, documents: Union[Document, List[Document]]) -> List[str]:
        """Insert one or more documents into the collection."""
        pass

    @abstractmethod
    def update(self, document_id: str, document: Document) -> bool:
        """Update a document by its ID."""
        pass

    @abstractmethod
    def delete(self, document_ids: Union[str, List[str]]) -> bool:
        """Delete one or more documents by their IDs."""
        pass

    @abstractmethod
    def get(self, document_id: str) -> Optional[Document]:
        """Retrieve a document by its ID."""
        pass

    @abstractmethod
    def get_many(self, document_ids: List[str]) -> List[Document]:
        """Retrieve multiple documents by their IDs."""
        pass

    @abstractmethod
    def search(
        self,
        query_text: Optional[str] = None,
        query_embedding: Optional[List[float]] = None,
        n_results: int = 10,
        where: Optional[Dict[str, Any]] = None,
        where_document: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """Search for documents using text or embedding similarity."""
        pass

    @abstractmethod
    def list_all(self, limit: Optional[int] = None, offset: int = 0) -> List[Document]:
        """List all documents in the collection."""
        pass

    @abstractmethod
    def count(self) -> int:
        """Get the total count of documents in the collection."""
        pass

    @abstractmethod
    def clear(self) -> bool:
        """Clear all documents from the collection."""
        pass
