"""ChromaDB storage implementation using repository design pattern."""

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union
from pathlib import Path
import chromadb
from chromadb import Collection, Settings
from chromadb.config import Settings as ChromaSettings
from chromadb.utils import embedding_functions
from src.types.data_repository import DataRepository
from src.types.document import Document
from src.types.search_result import SearchResult
from src.logger import get_logger

logger = get_logger(__name__)


def _sanitize_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sanitize metadata to be compatible with ChromaDB.
    ChromaDB only supports str, int, float, bool, and None values.
    Complex types are JSON-encoded with a __json__ prefix marker.
    """
    import json

    sanitized = {}
    for key, value in metadata.items():
        if value is None or isinstance(value, (str, int, float, bool)):
            sanitized[key] = value
        elif isinstance(value, list):
            # Check if list contains complex types (dicts, lists, objects)
            if value and any(isinstance(item, (dict, list)) or hasattr(item, '__dict__') for item in value):
                # JSON-encode lists with complex types and mark with prefix
                sanitized[key] = "__json__" + json.dumps(value)
            else:
                # Simple list - also JSON-encode but with different marker
                sanitized[key] = "__list__" + json.dumps(value)
        elif isinstance(value, dict):
            # Convert dict to JSON string with marker
            sanitized[key] = "__json__" + json.dumps(value)
        else:
            # Convert other types to string
            sanitized[key] = str(value)
    return sanitized


def _deserialize_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    """
    Deserialize metadata from ChromaDB format back to Python types.
    Handles __json__ and __list__ prefixed values.
    """
    import json

    deserialized = {}
    for key, value in metadata.items():
        if isinstance(value, str):
            if value.startswith("__json__"):
                # Decode JSON-encoded complex type
                try:
                    deserialized[key] = json.loads(value[8:])  # Skip "__json__" prefix
                except:
                    deserialized[key] = value
            elif value.startswith("__list__"):
                # Decode JSON-encoded list
                try:
                    deserialized[key] = json.loads(value[8:])  # Skip "__list__" prefix
                except:
                    deserialized[key] = value
            else:
                deserialized[key] = value
        else:
            deserialized[key] = value
    return deserialized


class ChromaDBStore(DataRepository):
    """Concrete implementation of ChromaDB repository."""

    def __init__(
        self,
        collection_name: str = "documents",
        persist_directory: Optional[str] = None,
        embedding_function: Optional[Any] = None,
        metadata: Optional[Dict[str, Any]] = None,
        distance_metric: str = "cosine"
    ):
        """
        Initialize ChromaDB store.

        Args:
            collection_name: Name of the collection
            persist_directory: Directory to persist the database
            embedding_function: Custom embedding function (optional)
            metadata: Collection metadata
            distance_metric: Distance metric for similarity search ('cosine', 'l2', 'ip')
        """
        self.collection_name = collection_name
        self.persist_directory = persist_directory
        self.distance_metric = distance_metric

        # Initialize ChromaDB client
        if persist_directory:
            Path(persist_directory).mkdir(parents=True, exist_ok=True)
            logger.debug(f"Initializing persistent ChromaDB client at {persist_directory}")
            settings = Settings(
                persist_directory=persist_directory,
                anonymized_telemetry=False
            )
            self.client = chromadb.PersistentClient(
                path=persist_directory,
                settings=settings
            )
        else:
            logger.debug("Initializing in-memory ChromaDB client")
            self.client = chromadb.Client(
                Settings(anonymized_telemetry=False)
            )

        # Set embedding function (None means we provide our own embeddings)
        self.embedding_function = embedding_function

        # Create or get collection
        try:
            self.collection = self.client.get_collection(
                name=collection_name,
                embedding_function=self.embedding_function
            )
            logger.info(f"Using existing collection '{collection_name}'")
        except Exception as e:
            # Catch both ValueError and NotFoundError
            logger.info(f"Collection '{collection_name}' not found, creating new one")
            self.collection = self.client.create_collection(
                name=collection_name,
                embedding_function=self.embedding_function,
                metadata=metadata or {"hnsw:space": distance_metric}
            )
            logger.info(f"Created new collection '{collection_name}' with {distance_metric} distance metric")

    def insert(self, documents: Union[Document, List[Document]]) -> List[str]:
        """Insert one or more documents into the collection."""
        if isinstance(documents, Document):
            documents = [documents]

        if not documents:
            logger.warning("No documents provided for insertion")
            return []

        ids = []
        contents = []
        metadatas = []
        embeddings = []

        for doc in documents:
            ids.append(doc.id)
            contents.append(doc.content)
            # Call to_dict() to properly serialize Paper fields into metadata
            doc_dict = doc.to_dict() if hasattr(doc, 'to_dict') else {"metadata": doc.metadata}
            metadatas.append(_sanitize_metadata(doc_dict.get("metadata", doc.metadata)))
            if doc.embedding:
                embeddings.append(doc.embedding)

        if embeddings and len(embeddings) == len(documents):
            self.collection.add(
                ids=ids,
                documents=contents,
                metadatas=metadatas,
                embeddings=embeddings
            )
            logger.debug(f"Inserted {len(ids)} documents with pre-computed embeddings")
        else:
            self.collection.add(
                ids=ids,
                documents=contents,
                metadatas=metadatas
            )
            logger.debug(f"Inserted {len(ids)} documents (embeddings will be computed)")

        logger.info(f"Successfully inserted {len(ids)} documents")
        return ids

    def update(self, document_id: str, document: Document) -> bool:
        """Update a document by its ID."""
        if not document_id:
            logger.error("Document ID is required for update")
            return False

        try:
            # Preserve the original document ID, don't use document.id
            update_params = {
                "ids": [document_id],
                "documents": [document.content],
                "metadatas": [_sanitize_metadata(document.metadata)]
            }

            if document.embedding:
                update_params["embeddings"] = [document.embedding]

            self.collection.update(**update_params)
            logger.debug(f"Successfully updated document {document_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to update document {document_id}: {e}")
            return False

    def delete(self, document_ids: Union[str, List[str]]) -> bool:
        """Delete one or more documents by their IDs."""
        try:
            if isinstance(document_ids, str):
                document_ids = [document_ids]

            if not document_ids:
                logger.warning("No document IDs provided for deletion")
                return False

            self.collection.delete(ids=document_ids)
            logger.info(f"Successfully deleted {len(document_ids)} document(s)")
            return True
        except Exception as e:
            logger.error(f"Failed to delete documents {document_ids}: {e}")
            return False

    def get(self, document_id: str) -> Optional[Document]:
        """Retrieve a document by its ID."""
        if not document_id:
            logger.error("Document ID is required for retrieval")
            return None

        try:
            result = self.collection.get(ids=[document_id])

            if result["ids"] and len(result["ids"]) > 0:
                logger.debug(f"Retrieved document {document_id}")
                metadata = result["metadatas"][0] if result["metadatas"] else {}
                return Document(
                    id=result["ids"][0],
                    content=result["documents"][0] if result["documents"] else "",
                    metadata=_deserialize_metadata(metadata),
                    embedding=result["embeddings"][0] if result.get("embeddings") else None
                )
            logger.debug(f"Document {document_id} not found")
            return None
        except Exception as e:
            logger.error(f"Failed to get document {document_id}: {e}")
            return None

    def get_many(self, document_ids: List[str]) -> List[Document]:
        """Retrieve multiple documents by their IDs."""
        if not document_ids:
            logger.warning("No document IDs provided for retrieval")
            return []

        try:
            result = self.collection.get(ids=document_ids)

            documents = []
            for i in range(len(result["ids"])):
                metadata = result["metadatas"][i] if result["metadatas"] else {}
                documents.append(Document(
                    id=result["ids"][i],
                    content=result["documents"][i] if result["documents"] else "",
                    metadata=_deserialize_metadata(metadata),
                    embedding=result["embeddings"][i] if result.get("embeddings") else None
                ))

            logger.debug(f"Retrieved {len(documents)} documents")
            return documents
        except Exception as e:
            logger.error(f"Failed to get documents {document_ids}: {e}")
            return []

    def search(
        self,
        query_text: Optional[str] = None,
        query_embedding: Optional[List[float]] = None,
        n_results: int = 10,
        where: Optional[Dict[str, Any]] = None,
        where_document: Optional[Dict[str, Any]] = None,
        exclude_bibliography: bool = True
    ) -> List[SearchResult]:
        """Search for documents using text or embedding similarity.

        Args:
            exclude_bibliography: If True, filters out chunks marked as bibliography (default: True)
        """
        try:
            # Add bibliography filter to where clause if enabled
            if exclude_bibliography:
                bibliography_filter = {"is_bibliography": False}
                if where:
                    # Combine with existing filters using $and
                    where = {"$and": [where, bibliography_filter]}
                else:
                    where = bibliography_filter

            if query_text:
                result = self.collection.query(
                    query_texts=[query_text],
                    n_results=n_results,
                    where=where,
                    where_document=where_document
                )
            elif query_embedding:
                result = self.collection.query(
                    query_embeddings=[query_embedding],
                    n_results=n_results,
                    where=where,
                    where_document=where_document
                )
            else:
                raise ValueError("Either query_text or query_embedding must be provided")

            search_results = []
            for i in range(len(result["ids"][0])):
                metadata = result["metadatas"][0][i] if result["metadatas"] else {}
                doc = Document(
                    id=result["ids"][0][i],
                    content=result["documents"][0][i] if result["documents"] else "",
                    metadata=_deserialize_metadata(metadata),
                    embedding=result["embeddings"][0][i] if result.get("embeddings") else None
                )
                distance = result["distances"][0][i]

                # Convert distance to score based on metric type
                if self.distance_metric == "cosine":
                    # Cosine distance: 0 = identical, 2 = opposite
                    score = 1.0 - (distance / 2.0)
                elif self.distance_metric == "l2":
                    # L2 distance: lower is better, use inverse
                    score = 1.0 / (1.0 + distance)
                else:  # ip (inner product)
                    # Inner product: higher is better, use directly
                    score = distance

                search_results.append(SearchResult(
                    document=doc,
                    distance=distance,
                    score=score
                ))

            logger.info(f"Search returned {len(search_results)} results")
            return search_results
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []

    def list_all(self, limit: Optional[int] = None, offset: int = 0) -> List[Document]:
        """List all documents in the collection."""
        try:
            # ChromaDB doesn't have direct pagination, so we get all and slice
            result = self.collection.get()

            documents = []
            for i in range(len(result["ids"])):
                metadata = result["metadatas"][i] if result["metadatas"] else {}
                documents.append(Document(
                    id=result["ids"][i],
                    content=result["documents"][i] if result["documents"] else "",
                    metadata=_deserialize_metadata(metadata),
                    embedding=result["embeddings"][i] if result.get("embeddings") else None
                ))

            # Apply offset and limit
            if limit:
                documents = documents[offset:offset + limit]
            else:
                documents = documents[offset:]

            logger.debug(f"Listed {len(documents)} documents (offset={offset}, limit={limit})")
            return documents
        except Exception as e:
            logger.error(f"Failed to list documents: {e}")
            return []

    def count(self) -> int:
        """Get the total count of documents in the collection."""
        try:
            count = self.collection.count()
            logger.debug(f"Collection contains {count} documents")
            return count
        except Exception as e:
            logger.error(f"Failed to get document count: {e}")
            return 0

    def clear(self) -> bool:
        """Clear all documents from the collection."""
        try:
            # Get all document IDs and delete them
            result = self.collection.get()
            if result["ids"]:
                count = len(result["ids"])
                self.collection.delete(ids=result["ids"])
                logger.warning(f"Cleared {count} documents from collection '{self.collection_name}'")
            else:
                logger.debug(f"Collection '{self.collection_name}' was already empty")
            return True
        except Exception as e:
            logger.error(f"Failed to clear collection: {e}")
            return False

    def upsert(self, documents: Union[Document, List[Document]]) -> List[str]:
        """Insert or update documents (convenience method)."""
        if isinstance(documents, Document):
            documents = [documents]

        if not documents:
            logger.warning("No documents provided for upsert")
            return []

        ids = []
        contents = []
        metadatas = []
        embeddings = []

        for doc in documents:
            ids.append(doc.id)
            contents.append(doc.content)
            # Call to_dict() to properly serialize Paper fields into metadata
            doc_dict = doc.to_dict() if hasattr(doc, 'to_dict') else {"metadata": doc.metadata}
            metadatas.append(_sanitize_metadata(doc_dict.get("metadata", doc.metadata)))
            if doc.embedding:
                embeddings.append(doc.embedding)

        if embeddings and len(embeddings) == len(documents):
            self.collection.upsert(
                ids=ids,
                documents=contents,
                metadatas=metadatas,
                embeddings=embeddings
            )
            logger.debug(f"Upserted {len(ids)} documents with pre-computed embeddings")
        else:
            self.collection.upsert(
                ids=ids,
                documents=contents,
                metadatas=metadatas
            )
            logger.debug(f"Upserted {len(ids)} documents (embeddings will be computed)")

        logger.info(f"Successfully upserted {len(ids)} documents")
        return ids

    def search_by_metadata(
        self,
        metadata_filter: Dict[str, Any],
        n_results: int = 10
    ) -> List[Document]:
        """Search documents by metadata filters."""
        try:
            result = self.collection.get(
                where=metadata_filter,
                limit=n_results
            )

            documents = []
            for i in range(len(result["ids"])):
                documents.append(Document(
                    id=result["ids"][i],
                    content=result["documents"][i] if result["documents"] else "",
                    metadata=result["metadatas"][i] if result["metadatas"] else {},
                    embedding=result["embeddings"][i] if result.get("embeddings") else None
                ))

            logger.info(f"Metadata search returned {len(documents)} results")
            return documents
        except Exception as e:
            logger.error(f"Failed to search by metadata: {e}")
            return []

    def get_collection_info(self) -> Dict[str, Any]:
        """Get information about the collection."""
        info = {
            "name": self.collection_name,
            "count": self.count(),
            "persist_directory": self.persist_directory,
            "distance_metric": self.distance_metric,
            "metadata": self.collection.metadata if hasattr(self.collection, 'metadata') else {}
        }
        logger.debug(f"Collection info: {info}")
        return info

    def close(self) -> None:
        """
        Close ChromaDB client and cleanup resources.

        This method should be called during application shutdown to prevent
        multiprocessing semaphore leaks.
        """
        try:
            logger.debug(f"Closing ChromaDB store for collection '{self.collection_name}'")

            # Clear references to allow garbage collection
            if hasattr(self, 'collection'):
                del self.collection

            # Clear client reference
            if hasattr(self, 'client'):
                del self.client

            logger.info("ChromaDB store closed successfully")
        except Exception as e:
            logger.warning(f"Error during ChromaDB store cleanup: {e}")
