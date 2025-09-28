from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
import uuid
from datetime import datetime

from src.types.document import Document


@dataclass
class KeyConcept:
    """Represents a key concept or finding from the paper."""
    name: str
    description: str
    importance: str  # 'primary', 'secondary', 'supporting'

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "importance": self.importance
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KeyConcept":
        return cls(
            name=data["name"],
            description=data["description"],
            importance=data["importance"]
        )


@dataclass
class ResearchContribution:
    """Represents a research contribution made by the paper."""
    title: str
    description: str
    contribution_type: str  # 'theoretical', 'empirical', 'methodological', 'application'
    novelty_score: Optional[float] = None  # 0-1 scale

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "description": self.description,
            "contribution_type": self.contribution_type,
            "novelty_score": self.novelty_score
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ResearchContribution":
        return cls(
            title=data["title"],
            description=data["description"],
            contribution_type=data["contribution_type"],
            novelty_score=data.get("novelty_score")
        )


@dataclass
class TechnicalDetail:
    """Represents technical details like algorithms, models, or methods."""
    name: str
    detail_type: str  # 'algorithm', 'model', 'framework', 'technique', 'metric'
    description: str
    complexity: Optional[str] = None  # 'low', 'medium', 'high'

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "detail_type": self.detail_type,
            "description": self.description,
            "complexity": self.complexity
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TechnicalDetail":
        return cls(
            name=data["name"],
            detail_type=data["detail_type"],
            description=data["description"],
            complexity=data.get("complexity")
        )


@dataclass
class RelatedWork:
    """Represents related work and how this paper builds upon it."""
    paper_title: str
    relationship: str  # 'extends', 'improves', 'challenges', 'applies', 'combines'
    description: str
    arxiv_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "paper_title": self.paper_title,
            "relationship": self.relationship,
            "description": self.description,
            "arxiv_id": self.arxiv_id
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RelatedWork":
        return cls(
            paper_title=data["paper_title"],
            relationship=data["relationship"],
            description=data["description"],
            arxiv_id=data.get("arxiv_id")
        )


@dataclass
class ArxivOverviewDocument(Document):
    """High-level overview document for ArXiv papers with structured metadata."""

    # Basic Paper Information
    arxiv_id: Optional[str] = None
    title: Optional[str] = None
    authors: List[str] = field(default_factory=list)
    published_date: Optional[str] = None
    version: Optional[int] = None

    # Categorization and Topics
    primary_category: Optional[str] = None  # Main arXiv category (e.g., 'cs.LG')
    categories: List[str] = field(default_factory=list)  # All arXiv categories
    research_area: Optional[str] = None  # High-level area (e.g., 'Machine Learning')
    subdomain: Optional[str] = None  # Specific subdomain (e.g., 'Reinforcement Learning')
    topics: List[str] = field(default_factory=list)  # Extracted topic keywords
    tags: List[str] = field(default_factory=list)  # User or system-generated tags

    # Summary and Analysis
    executive_summary: Optional[str] = None  # Brief high-level summary
    problem_statement: Optional[str] = None  # What problem does this solve?
    approach: Optional[str] = None  # How does it solve the problem?
    main_results: Optional[str] = None  # Key findings and outcomes
    limitations: Optional[str] = None  # Known limitations or future work

    # Structured Components
    key_concepts: List[KeyConcept] = field(default_factory=list)
    contributions: List[ResearchContribution] = field(default_factory=list)
    technical_details: List[TechnicalDetail] = field(default_factory=list)
    related_works: List[RelatedWork] = field(default_factory=list)

    # Impact and Metrics
    citation_count: Optional[int] = None
    influence_score: Optional[float] = None  # Computed influence metric
    readability_score: Optional[float] = None  # Text complexity score
    technical_depth: Optional[str] = None  # 'introductory', 'intermediate', 'advanced', 'expert'

    # Practical Information
    has_code: bool = False
    has_datasets: bool = False
    has_experiments: bool = False
    reproducibility_score: Optional[float] = None  # 0-1 scale
    implementation_languages: List[str] = field(default_factory=list)
    frameworks_used: List[str] = field(default_factory=list)

    # Applications and Use Cases
    applications: List[str] = field(default_factory=list)  # Potential applications
    industry_relevance: List[str] = field(default_factory=list)  # Relevant industries

    # Processing Metadata
    extraction_date: Optional[str] = None
    extraction_method: Optional[str] = None  # Method used to generate overview
    confidence_score: Optional[float] = None  # Confidence in extracted information

    def to_dict(self) -> Dict[str, Any]:
        """Convert overview document to dictionary format."""
        base_dict = super().to_dict()

        overview_metadata = {
            # Basic Information
            "arxiv_id": self.arxiv_id,
            "title": self.title,
            "authors": self.authors,
            "published_date": self.published_date,
            "version": self.version,

            # Categorization
            "primary_category": self.primary_category,
            "categories": self.categories,
            "research_area": self.research_area,
            "subdomain": self.subdomain,
            "topics": self.topics,
            "tags": self.tags,

            # Summary
            "executive_summary": self.executive_summary,
            "problem_statement": self.problem_statement,
            "approach": self.approach,
            "main_results": self.main_results,
            "limitations": self.limitations,

            # Structured Components
            "key_concepts": [kc.to_dict() for kc in self.key_concepts],
            "contributions": [c.to_dict() for c in self.contributions],
            "technical_details": [td.to_dict() for td in self.technical_details],
            "related_works": [rw.to_dict() for rw in self.related_works],

            # Impact
            "citation_count": self.citation_count,
            "influence_score": self.influence_score,
            "readability_score": self.readability_score,
            "technical_depth": self.technical_depth,

            # Practical
            "has_code": self.has_code,
            "has_datasets": self.has_datasets,
            "has_experiments": self.has_experiments,
            "reproducibility_score": self.reproducibility_score,
            "implementation_languages": self.implementation_languages,
            "frameworks_used": self.frameworks_used,

            # Applications
            "applications": self.applications,
            "industry_relevance": self.industry_relevance,

            # Processing
            "extraction_date": self.extraction_date,
            "extraction_method": self.extraction_method,
            "confidence_score": self.confidence_score,

            # Mark this as an overview document
            "document_type": "overview"
        }

        base_dict["metadata"].update(overview_metadata)
        return base_dict

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ArxivOverviewDocument":
        """Create overview document from dictionary."""
        metadata = data.get("metadata", {})

        return cls(
            # Base Document fields
            id=data.get("id", str(uuid.uuid4())),
            content=data.get("content", ""),
            metadata=metadata,
            embedding=data.get("embedding"),

            # Basic Information
            arxiv_id=metadata.get("arxiv_id"),
            title=metadata.get("title"),
            authors=metadata.get("authors", []),
            published_date=metadata.get("published_date"),
            version=metadata.get("version"),

            # Categorization
            primary_category=metadata.get("primary_category"),
            categories=metadata.get("categories", []),
            research_area=metadata.get("research_area"),
            subdomain=metadata.get("subdomain"),
            topics=metadata.get("topics", []),
            tags=metadata.get("tags", []),

            # Summary
            executive_summary=metadata.get("executive_summary"),
            problem_statement=metadata.get("problem_statement"),
            approach=metadata.get("approach"),
            main_results=metadata.get("main_results"),
            limitations=metadata.get("limitations"),

            # Structured Components
            key_concepts=[KeyConcept.from_dict(kc) for kc in metadata.get("key_concepts", [])],
            contributions=[ResearchContribution.from_dict(c) for c in metadata.get("contributions", [])],
            technical_details=[TechnicalDetail.from_dict(td) for td in metadata.get("technical_details", [])],
            related_works=[RelatedWork.from_dict(rw) for rw in metadata.get("related_works", [])],

            # Impact
            citation_count=metadata.get("citation_count"),
            influence_score=metadata.get("influence_score"),
            readability_score=metadata.get("readability_score"),
            technical_depth=metadata.get("technical_depth"),

            # Practical
            has_code=metadata.get("has_code", False),
            has_datasets=metadata.get("has_datasets", False),
            has_experiments=metadata.get("has_experiments", False),
            reproducibility_score=metadata.get("reproducibility_score"),
            implementation_languages=metadata.get("implementation_languages", []),
            frameworks_used=metadata.get("frameworks_used", []),

            # Applications
            applications=metadata.get("applications", []),
            industry_relevance=metadata.get("industry_relevance", []),

            # Processing
            extraction_date=metadata.get("extraction_date"),
            extraction_method=metadata.get("extraction_method"),
            confidence_score=metadata.get("confidence_score")
        )

    def add_key_concept(self, name: str, description: str, importance: str = "secondary"):
        """Add a key concept to the overview."""
        self.key_concepts.append(KeyConcept(
            name=name,
            description=description,
            importance=importance
        ))

    def add_contribution(self, title: str, description: str,
                        contribution_type: str, novelty_score: Optional[float] = None):
        """Add a research contribution."""
        self.contributions.append(ResearchContribution(
            title=title,
            description=description,
            contribution_type=contribution_type,
            novelty_score=novelty_score
        ))

    def add_technical_detail(self, name: str, detail_type: str,
                            description: str, complexity: Optional[str] = None):
        """Add a technical detail."""
        self.technical_details.append(TechnicalDetail(
            name=name,
            detail_type=detail_type,
            description=description,
            complexity=complexity
        ))

    def add_related_work(self, paper_title: str, relationship: str,
                        description: str, arxiv_id: Optional[str] = None):
        """Add a related work reference."""
        self.related_works.append(RelatedWork(
            paper_title=paper_title,
            relationship=relationship,
            description=description,
            arxiv_id=arxiv_id
        ))

    def generate_summary_content(self) -> str:
        """Generate a text summary from the structured overview data."""
        sections = []

        if self.executive_summary:
            sections.append(f"# {self.title or 'Paper Overview'}\n\n{self.executive_summary}")

        if self.problem_statement:
            sections.append(f"## Problem Statement\n{self.problem_statement}")

        if self.approach:
            sections.append(f"## Approach\n{self.approach}")

        if self.main_results:
            sections.append(f"## Main Results\n{self.main_results}")

        if self.key_concepts:
            concept_list = "\n".join([f"- **{kc.name}**: {kc.description}"
                                     for kc in self.key_concepts])
            sections.append(f"## Key Concepts\n{concept_list}")

        if self.contributions:
            contrib_list = "\n".join([f"- {c.title}: {c.description}"
                                     for c in self.contributions])
            sections.append(f"## Contributions\n{contrib_list}")

        if self.topics:
            sections.append(f"## Topics\n{', '.join(self.topics)}")

        if self.tags:
            sections.append(f"## Tags\n{', '.join(self.tags)}")

        return "\n\n".join(sections)

    def update_content_from_structure(self):
        """Update the document content field based on structured data."""
        self.content = self.generate_summary_content()