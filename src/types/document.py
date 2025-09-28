from typing import Tuple
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
import uuid


@dataclass
class PageSection:
    """Represents a section of text from a PDF page."""
    text: str
    page_num: int
    bbox: Optional[Tuple[float, float, float, float]] = None
    font_size: Optional[float] = None
    font_name: Optional[str] = None
    section_type: str = "body"


@dataclass
class Document:
    """Document model for ChromaDB storage."""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    content: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    embedding: Optional[List[float]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert document to dictionary format."""
        return {
            "id": self.id,
            "content": self.content,
            "metadata": self.metadata,
            "embedding": self.embedding
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Document":
        """Create document from dictionary."""
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            content=data.get("content", ""),
            metadata=data.get("metadata", {}),
            embedding=data.get("embedding")
        )
