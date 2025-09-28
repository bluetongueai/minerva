from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
import uuid

from src.types.document import Document


@dataclass
class CodeLink:
    """Represents a link to code resources."""
    url: str
    link_type: str  # 'github', 'gitlab', 'download', 'webpage', etc.
    description: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "link_type": self.link_type,
            "description": self.description
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CodeLink":
        return cls(
            url=data["url"],
            link_type=data["link_type"],
            description=data.get("description")
        )


@dataclass
class DatasetLink:
    """Represents a link to dataset resources."""
    url: str
    name: Optional[str] = None
    dataset_type: Optional[str] = None  # 'huggingface', 'kaggle', 'zenodo', 'custom', etc.
    description: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "name": self.name,
            "dataset_type": self.dataset_type,
            "description": self.description
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DatasetLink":
        return cls(
            url=data["url"],
            name=data.get("name"),
            dataset_type=data.get("dataset_type"),
            description=data.get("description")
        )


@dataclass
class Reference:
    """Represents a bibliographic reference."""
    title: str
    authors: List[str] = field(default_factory=list)
    year: Optional[int] = None
    venue: Optional[str] = None  # conference, journal, etc.
    arxiv_id: Optional[str] = None
    doi: Optional[str] = None
    url: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "authors": self.authors,
            "year": self.year,
            "venue": self.venue,
            "arxiv_id": self.arxiv_id,
            "doi": self.doi,
            "url": self.url
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Reference":
        return cls(
            title=data["title"],
            authors=data.get("authors", []),
            year=data.get("year"),
            venue=data.get("venue"),
            arxiv_id=data.get("arxiv_id"),
            doi=data.get("doi"),
            url=data.get("url")
        )


@dataclass
class ArxivDocument(Document):
    """Extended document model for ArXiv research papers."""

    arxiv_id: Optional[str] = None
    title: Optional[str] = None
    authors: List[str] = field(default_factory=list)
    abstract: Optional[str] = None
    published_date: Optional[str] = None
    categories: List[str] = field(default_factory=list)

    # Extracted resources
    code_links: List[CodeLink] = field(default_factory=list)
    dataset_links: List[DatasetLink] = field(default_factory=list)
    references: List[Reference] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert document to dictionary format with proper serialization."""
        base_dict = super().to_dict()

        # Serialize arxiv-specific fields to metadata
        arxiv_metadata = {
            "arxiv_id": self.arxiv_id,
            "title": self.title,
            "authors": self.authors,
            "abstract": self.abstract,
            "published_date": self.published_date,
            "categories": self.categories,
            "code_links": [link.to_dict() for link in self.code_links],
            "dataset_links": [link.to_dict() for link in self.dataset_links],
            "references": [ref.to_dict() for ref in self.references]
        }

        # Merge with existing metadata
        base_dict["metadata"].update(arxiv_metadata)

        return base_dict

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ArxivDocument":
        """Create ArxivDocument from dictionary with proper deserialization."""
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
            abstract=metadata.get("abstract"),
            published_date=metadata.get("published_date"),
            categories=metadata.get("categories", []),
            code_links=[CodeLink.from_dict(link) for link in metadata.get("code_links", [])],
            dataset_links=[DatasetLink.from_dict(link) for link in metadata.get("dataset_links", [])],
            references=[Reference.from_dict(ref) for ref in metadata.get("references", [])]
        )

    def add_code_link(self, url: str, link_type: str, description: Optional[str] = None):
        """Add a code link to the document."""
        self.code_links.append(CodeLink(url=url, link_type=link_type, description=description))

    def add_dataset_link(self, url: str, name: Optional[str] = None,
                         dataset_type: Optional[str] = None, description: Optional[str] = None):
        """Add a dataset link to the document."""
        self.dataset_links.append(DatasetLink(
            url=url, name=name, dataset_type=dataset_type, description=description
        ))

    def add_reference(self, title: str, authors: Optional[List[str]] = None,
                     year: Optional[int] = None, venue: Optional[str] = None,
                     arxiv_id: Optional[str] = None, doi: Optional[str] = None,
                     url: Optional[str] = None):
        """Add a reference to the document."""
        self.references.append(Reference(
            title=title,
            authors=authors or [],
            year=year,
            venue=venue,
            arxiv_id=arxiv_id,
            doi=doi,
            url=url
        ))
