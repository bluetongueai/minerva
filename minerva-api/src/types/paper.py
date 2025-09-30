from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
import uuid

from src.types.document import Document


@dataclass
class Paper(Document):
    """Extended document model for ArXiv research papers."""

    title: str = ""
    authors: List[str] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)
    url: Optional[str] = None
    arxiv_id: Optional[str] = None
    published_date: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert document to dictionary format with proper serialization."""
        base_dict = super().to_dict()

        # Serialize arxiv-specific fields to metadata
        arxiv_metadata = {
            "arxiv_id": self.arxiv_id,
            "title": self.title,
            "authors": self.authors,
            "url": self.url,
            "published_date": self.published_date,
            "categories": self.categories,
        }

        # Merge with existing metadata
        base_dict["metadata"].update(arxiv_metadata)

        return base_dict

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Paper":
        """Create Paper from dictionary with proper deserialization."""
        metadata = data.get("metadata", {})

        # Extract arxiv-specific fields from metadata
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            content=data.get("content", ""),
            metadata=metadata,
            embedding=data.get("embedding"),
            arxiv_id=metadata.get("arxiv_id"),
            title=metadata.get("title"),
            authors=metadata.get("authors", []),
            url=metadata.get("url"),
            published_date=metadata.get("published_date"),
            categories=metadata.get("categories", []),
        )
