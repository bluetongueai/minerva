from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
import uuid

from src.types.document import Document


@dataclass
class Summary(Document):
    """
    Summary document for papers stored in ChromaDB.

    Contains essential metadata needed to reconstruct Paper objects and provide
    searchable summaries. This is stored alongside chunks to enable paper-level
    retrieval and reconstruction.
    """

    # Core metadata (for reconstruction)
    title: str = ""
    authors: List[str] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)
    arxiv_id: Optional[str] = None
    url: Optional[str] = None
    published_date: Optional[str] = None
    pdf_path: Optional[str] = None

    # Summary content (searchable)
    abstract: str = ""
    problem_statement: str = ""
    approach: str = ""
    main_results: str = ""
    limitations: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Convert summary to dictionary format with proper serialization."""
        base_dict = super().to_dict()

        # Mark this as a summary document
        base_dict["metadata"]["type"] = "summary"

        # Serialize paper metadata
        paper_metadata = {
            "arxiv_id": self.arxiv_id,
            "title": self.title,
            "authors": self.authors,
            "url": self.url,
            "published_date": self.published_date,
            "categories": self.categories,
            "pdf_path": self.pdf_path,
            "abstract": self.abstract,
            "problem_statement": self.problem_statement,
            "approach": self.approach,
            "main_results": self.main_results,
            "limitations": self.limitations,
        }

        # Merge with existing metadata
        base_dict["metadata"].update(paper_metadata)

        # Content is the searchable summary text
        base_dict["content"] = self._build_content()

        return base_dict

    def _build_content(self) -> str:
        """Build searchable content from summary fields."""
        parts = []

        if self.title:
            parts.append(f"Title: {self.title}")
        if self.authors:
            parts.append(f"Authors: {', '.join(self.authors)}")
        if self.abstract:
            parts.append(f"Abstract: {self.abstract}")
        if self.problem_statement:
            parts.append(f"Problem: {self.problem_statement}")
        if self.approach:
            parts.append(f"Approach: {self.approach}")
        if self.main_results:
            parts.append(f"Results: {self.main_results}")
        if self.limitations:
            parts.append(f"Limitations: {self.limitations}")

        return "\n\n".join(parts)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Summary":
        """Create Summary from dictionary with proper deserialization."""
        metadata = data.get("metadata", {})

        return cls(
            id=data.get("id", str(uuid.uuid4())),
            content=data.get("content", ""),
            metadata=metadata,
            embedding=data.get("embedding"),
            arxiv_id=metadata.get("arxiv_id"),
            title=metadata.get("title", ""),
            authors=metadata.get("authors", []),
            url=metadata.get("url"),
            published_date=metadata.get("published_date"),
            categories=metadata.get("categories", []),
            pdf_path=metadata.get("pdf_path"),
            abstract=metadata.get("abstract", ""),
            problem_statement=metadata.get("problem_statement", ""),
            approach=metadata.get("approach", ""),
            main_results=metadata.get("main_results", ""),
            limitations=metadata.get("limitations", ""),
        )

