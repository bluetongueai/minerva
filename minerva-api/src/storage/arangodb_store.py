"""ArangoDB graph store implementation for knowledge graph management."""

from typing import Any, Dict, List, Optional, Tuple, Union
from dataclasses import asdict
import uuid

from arango import ArangoClient
from arango.database import StandardDatabase
from arango.graph import Graph
from arango.exceptions import (
    DatabaseCreateError,
    GraphCreateError,
    DocumentInsertError,
    DocumentGetError,
    DocumentUpdateError,
    DocumentDeleteError,
    AQLQueryExecuteError,
)

from src.config import GraphStoreConfig
from src.types.paper import Paper
from src.types.reference import Reference
from src.logger import get_logger

logger = get_logger(__name__)


class ArangoDBGraphStore:
    """
    ArangoDB-based graph store for managing knowledge graphs of academic papers.

    This store manages:

    **Document Collections (Nodes):**
    - Papers: Academic papers with full metadata
    - Authors: Author entities
    - Concepts: Technical concepts with label, description, type, context
    - References: Bibliographic citations
    - Datasets: Research datasets
    - Source Code: Code repositories and implementations

    **Edge Collections (Relationships):**
    - cites: Paper-to-paper citations
    - authored_by: Paper-to-author authorship
    - references_concept: Paper-to-concept references
    - related_to: General paper-to-paper relationships
    - uses_dataset: Paper-to-dataset usage
    - provides_code: Paper-to-source code
    - concept_related: Concept-to-concept relationships
    - contradicts: Paper-to-paper contradictions/refutations
    - builds_upon: Paper-to-paper extensions/improvements
    - cites_reference: Paper-to-reference citations

    All insert and edge creation methods are idempotent.
    """

    def __init__(self, config: GraphStoreConfig):
        """
        Initialize ArangoDB graph store.

        Args:
            config: Graph store configuration
        """
        self.config = config
        self.client: Optional[ArangoClient] = None
        self.db: Optional[StandardDatabase] = None
        self.graph: Optional[Graph] = None

        if config.enabled:
            self._connect()
            self._initialize_graph()

    def _connect(self) -> None:
        """Establish connection to ArangoDB."""
        try:
            # Determine connection URL
            if self.config.url:
                url = self.config.url
            else:
                protocol = "https" if self.config.verify_ssl else "http"
                url = f"{protocol}://{self.config.host}:{self.config.port}"

            logger.info(f"Connecting to ArangoDB at {url}")

            # Create client
            self.client = ArangoClient(
                hosts=url,
                request_timeout=self.config.timeout,
                verify_override=self.config.verify_ssl
            )

            # Connect to system database to create/access user database
            sys_db = self.client.db(
                "_system",
                username=self.config.username,
                password=self.config.password
            )

            # Create database if it doesn't exist
            if not sys_db.has_database(self.config.database):
                logger.info(f"Creating database '{self.config.database}'")
                sys_db.create_database(self.config.database)

            # Connect to user database
            self.db = self.client.db(
                self.config.database,
                username=self.config.username,
                password=self.config.password
            )

            logger.info(f"Successfully connected to database '{self.config.database}'")

        except Exception as e:
            logger.error(f"Failed to connect to ArangoDB: {e}")
            raise

    def _initialize_graph(self) -> None:
        """Initialize graph structure with collections and edge definitions."""
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            # Create document collections
            for collection_name in [
                self.config.papers_collection,
                self.config.authors_collection,
                self.config.concepts_collection,
                self.config.references_collection,
                self.config.datasets_collection,
                self.config.source_code_collection,
            ]:
                if not self.db.has_collection(collection_name):
                    logger.info(f"Creating document collection '{collection_name}'")
                    self.db.create_collection(collection_name)

            # Create edge collections
            for edge_collection_name in [
                self.config.cites_collection,
                self.config.authored_by_collection,
                self.config.references_concept_collection,
                self.config.related_to_collection,
                self.config.uses_dataset_collection,
                self.config.provides_code_collection,
                self.config.concept_related_collection,
                self.config.contradicts_collection,
                self.config.builds_upon_collection,
                self.config.cites_reference_collection,
            ]:
                if not self.db.has_collection(edge_collection_name):
                    logger.info(f"Creating edge collection '{edge_collection_name}'")
                    self.db.create_collection(edge_collection_name, edge=True)

            # Create or get graph
            if not self.db.has_graph(self.config.graph_name):
                logger.info(f"Creating graph '{self.config.graph_name}'")
                self.graph = self.db.create_graph(self.config.graph_name)

                # Define edge relationships
                edge_definitions = [
                    {
                        "edge_collection": self.config.cites_collection,
                        "from_vertex_collections": [self.config.papers_collection],
                        "to_vertex_collections": [self.config.papers_collection],
                    },
                    {
                        "edge_collection": self.config.authored_by_collection,
                        "from_vertex_collections": [self.config.papers_collection],
                        "to_vertex_collections": [self.config.authors_collection],
                    },
                    {
                        "edge_collection": self.config.references_concept_collection,
                        "from_vertex_collections": [self.config.papers_collection],
                        "to_vertex_collections": [self.config.concepts_collection],
                    },
                    {
                        "edge_collection": self.config.related_to_collection,
                        "from_vertex_collections": [self.config.papers_collection],
                        "to_vertex_collections": [self.config.papers_collection],
                    },
                    {
                        "edge_collection": self.config.uses_dataset_collection,
                        "from_vertex_collections": [self.config.papers_collection],
                        "to_vertex_collections": [self.config.datasets_collection],
                    },
                    {
                        "edge_collection": self.config.provides_code_collection,
                        "from_vertex_collections": [self.config.papers_collection],
                        "to_vertex_collections": [self.config.source_code_collection],
                    },
                    {
                        "edge_collection": self.config.concept_related_collection,
                        "from_vertex_collections": [self.config.concepts_collection],
                        "to_vertex_collections": [self.config.concepts_collection],
                    },
                    {
                        "edge_collection": self.config.contradicts_collection,
                        "from_vertex_collections": [self.config.papers_collection],
                        "to_vertex_collections": [self.config.papers_collection],
                    },
                    {
                        "edge_collection": self.config.builds_upon_collection,
                        "from_vertex_collections": [self.config.papers_collection],
                        "to_vertex_collections": [self.config.papers_collection],
                    },
                    {
                        "edge_collection": self.config.cites_reference_collection,
                        "from_vertex_collections": [self.config.papers_collection],
                        "to_vertex_collections": [self.config.references_collection],
                    },
                ]

                for edge_def in edge_definitions:
                    self.graph.create_edge_definition(
                        edge_collection=edge_def["edge_collection"],
                        from_vertex_collections=edge_def["from_vertex_collections"],
                        to_vertex_collections=edge_def["to_vertex_collections"],
                    )
            else:
                self.graph = self.db.graph(self.config.graph_name)

            logger.info(f"Graph '{self.config.graph_name}' initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize graph structure: {e}")
            raise

    def insert_paper(self, paper: Paper, is_placeholder: bool = False) -> str:
        """
        Insert or update a paper node into the graph (idempotent).

        If a placeholder node exists, it will be upgraded to a full node.

        Args:
            paper: Paper document to insert
            is_placeholder: Whether this is a placeholder node (minimal data)

        Returns:
            Document key (_key) of the inserted/updated paper
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.papers_collection)

            # Prepare paper document
            # Handle both Paper and PaperOverview types
            abstract = getattr(paper, 'abstract', None) or getattr(paper, 'executive_summary', None)

            paper_doc = {
                "_key": paper.id,
                "arxiv_id": paper.arxiv_id,
                "title": paper.title,
                "authors": paper.authors if paper.authors else [],
                "abstract": abstract,
                "published_date": paper.published_date,
                "categories": paper.categories if paper.categories else [],
                "content": paper.content,
                "metadata": paper.metadata or {},
                "is_placeholder": is_placeholder,
            }

            # Check if node exists
            if collection.has(paper.id):
                existing = collection.get(paper.id)
                was_placeholder = existing.get("is_placeholder", False)

                # If upgrading from placeholder to full node, log it
                if was_placeholder and not is_placeholder:
                    logger.info(f"Upgrading placeholder to full paper node: {paper.id}")

                # Always update with new data (placeholders get backfilled)
                collection.update({"_key": paper.id}, paper_doc)
                logger.debug(f"Updated paper node: {paper.id}")
            else:
                result = collection.insert(paper_doc)
                logger.debug(f"Inserted paper node: {paper.id} (placeholder={is_placeholder})")

            return paper.id

        except Exception as e:
            logger.error(f"Failed to upsert paper {paper.id}: {e}")
            raise

    def insert_author(self, author_name: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        """
        Insert or get an author node.

        Args:
            author_name: Author's name
            metadata: Additional metadata about the author

        Returns:
            Document key of the author node
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.authors_collection)

            # Use normalized name as key
            author_key = author_name.lower().replace(" ", "_")

            # Check if author exists
            if collection.has(author_key):
                return author_key

            # Insert new author
            author_doc = {
                "_key": author_key,
                "name": author_name,
                "metadata": metadata or {},
            }

            result = collection.insert(author_doc, overwrite=False)
            logger.debug(f"Inserted author node: {author_name}")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to insert author {author_name}: {e}")
            raise

    def insert_concept(
        self,
        concept_name: str,
        description: Optional[str] = None,
        concept_type: Optional[str] = None,
        context: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Insert or update a concept node with full data.

        Args:
            concept_name: Name/label of the concept
            description: Description of the concept
            concept_type: Type/category of the concept
            context: Context in which the concept appears
            metadata: Additional metadata about the concept

        Returns:
            Document key of the concept node
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.concepts_collection)

            # Use normalized name as key - remove invalid characters
            import re
            # Remove newlines, tabs, and other whitespace, then replace spaces with underscores
            clean_name = re.sub(r'\s+', ' ', concept_name.strip())
            concept_key = clean_name.lower().replace(" ", "_")
            # Remove any remaining invalid characters for ArangoDB keys
            concept_key = re.sub(r'[^a-z0-9_\-]', '_', concept_key)

            # Build concept document
            concept_doc = {
                "_key": concept_key,
                "label": concept_name,
                "name": concept_name,  # Keep for backward compatibility
                "description": description,
                "type": concept_type,
                "context": context,
                "metadata": metadata or {},
            }

            # Upsert: insert if doesn't exist, update if exists
            if collection.has(concept_key):
                # Update existing concept with new data (merge)
                existing = collection.get(concept_key)
                # Merge metadata
                merged_metadata = {**existing.get("metadata", {}), **concept_doc["metadata"]}
                concept_doc["metadata"] = merged_metadata
                # Update non-null fields
                update_doc = {k: v for k, v in concept_doc.items() if v is not None}
                collection.update({"_key": concept_key}, update_doc)
                logger.debug(f"Updated concept node: {concept_name}")
            else:
                # Insert new concept
                result = collection.insert(concept_doc, overwrite=False)
                logger.debug(f"Inserted concept node: {concept_name}")

            return concept_key

        except Exception as e:
            logger.error(f"Failed to insert/update concept {concept_name}: {e}")
            raise

    def insert_reference(
        self,
        title: str,
        authors: Optional[List[str]] = None,
        year: Optional[int] = None,
        venue: Optional[str] = None,
        arxiv_id: Optional[str] = None,
        doi: Optional[str] = None,
        url: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Insert or get a reference node.

        Args:
            title: Reference title
            authors: List of author names
            year: Publication year
            venue: Venue/journal/conference
            arxiv_id: ArXiv ID if available
            doi: DOI if available
            url: URL if available
            metadata: Additional metadata

        Returns:
            Document key of the reference node
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.references_collection)

            # Generate key from arxiv_id, doi, or normalized title
            import re
            import hashlib
            if arxiv_id:
                ref_key = f"arxiv_{arxiv_id.replace('.', '_')}"
            elif doi:
                # Normalize DOI to valid key
                ref_key = f"doi_{hashlib.md5(doi.encode()).hexdigest()[:16]}"
            else:
                # Use hash of normalized title
                clean_title = re.sub(r'\s+', ' ', title.strip().lower())
                ref_key = f"ref_{hashlib.md5(clean_title.encode()).hexdigest()[:16]}"

            # Check if reference exists
            if collection.has(ref_key):
                return ref_key

            # Insert new reference
            ref_doc = {
                "_key": ref_key,
                "title": title,
                "authors": authors or [],
                "year": year,
                "venue": venue,
                "arxiv_id": arxiv_id,
                "doi": doi,
                "url": url,
                "metadata": metadata or {},
            }

            result = collection.insert(ref_doc, overwrite=False)
            logger.debug(f"Inserted reference node: {title}")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to insert reference {title}: {e}")
            raise

    def insert_dataset(
        self,
        name: str,
        description: Optional[str] = None,
        url: Optional[str] = None,
        license: Optional[str] = None,
        labeled: Optional[bool] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Insert or get a dataset node.

        Args:
            name: Dataset name
            description: Dataset description
            url: Dataset URL
            license: Dataset license
            labeled: Whether dataset is labeled
            metadata: Additional metadata

        Returns:
            Document key of the dataset node
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.datasets_collection)

            # Normalize name to key
            import re
            clean_name = re.sub(r'\s+', ' ', name.strip())
            dataset_key = clean_name.lower().replace(" ", "_")
            dataset_key = re.sub(r'[^a-z0-9_\-]', '_', dataset_key)

            # Build dataset document
            dataset_doc = {
                "_key": dataset_key,
                "name": name,
                "description": description,
                "url": url,
                "license": license,
                "labeled": labeled,
                "metadata": metadata or {},
            }

            # Upsert
            if collection.has(dataset_key):
                existing = collection.get(dataset_key)
                merged_metadata = {**existing.get("metadata", {}), **dataset_doc["metadata"]}
                dataset_doc["metadata"] = merged_metadata
                update_doc = {k: v for k, v in dataset_doc.items() if v is not None}
                collection.update({"_key": dataset_key}, update_doc)
                logger.debug(f"Updated dataset node: {name}")
            else:
                result = collection.insert(dataset_doc, overwrite=False)
                logger.debug(f"Inserted dataset node: {name}")

            return dataset_key

        except Exception as e:
            logger.error(f"Failed to insert/update dataset {name}: {e}")
            raise

    def insert_source_code(
        self,
        url: str,
        language: Optional[str] = None,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Insert or get a source code node.

        Args:
            url: Repository/code URL
            language: Programming language
            description: Code description
            metadata: Additional metadata

        Returns:
            Document key of the source code node
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.source_code_collection)

            # Use URL hash as key
            import hashlib
            url_hash = hashlib.md5(url.encode()).hexdigest()[:16]
            code_key = f"code_{url_hash}"

            # Check if exists
            if collection.has(code_key):
                return code_key

            # Insert new source code
            code_doc = {
                "_key": code_key,
                "url": url,
                "language": language,
                "description": description,
                "metadata": metadata or {},
            }

            result = collection.insert(code_doc, overwrite=False)
            logger.debug(f"Inserted source code node: {url}")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to insert source code {url}: {e}")
            raise

    def create_citation_edge(
        self,
        citing_paper_id: str,
        cited_paper_id: str,
        cited_paper_title: Optional[str] = None,
        cited_paper_arxiv_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create a citation edge between two papers (idempotent).

        If the cited paper doesn't exist, creates a placeholder node.

        Args:
            citing_paper_id: ID of the paper that cites
            cited_paper_id: ID of the paper being cited
            cited_paper_title: Title of cited paper (for placeholder)
            cited_paper_arxiv_id: ArXiv ID of cited paper (for placeholder)
            metadata: Additional edge metadata

        Returns:
            Edge document key
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            papers_collection = self.db.collection(self.config.papers_collection)
            cites_collection = self.db.collection(self.config.cites_collection)

            # Create placeholder node if cited paper doesn't exist
            if not papers_collection.has(cited_paper_id):
                logger.debug(f"Creating placeholder node for cited paper: {cited_paper_id}")
                placeholder_doc = {
                    "_key": cited_paper_id,
                    "arxiv_id": cited_paper_arxiv_id or cited_paper_id,
                    "title": cited_paper_title or "Unknown",
                    "authors": [],
                    "abstract": None,
                    "published_date": None,
                    "categories": [],
                    "content": "",
                    "metadata": {},
                    "is_placeholder": True,
                }
                papers_collection.insert(placeholder_doc, overwrite=False)
                logger.info(f"Created placeholder paper node: {cited_paper_id}")

            from_vertex = f"{self.config.papers_collection}/{citing_paper_id}"
            to_vertex = f"{self.config.papers_collection}/{cited_paper_id}"

            # Check if edge already exists
            existing = cites_collection.find({"_from": from_vertex, "_to": to_vertex}, limit=1)
            for edge in existing:
                logger.debug(f"Citation edge already exists: {citing_paper_id} -> {cited_paper_id}")
                return edge["_key"]

            # Create new edge
            edge_doc = {
                "_from": from_vertex,
                "_to": to_vertex,
                "metadata": metadata or {},
            }

            result = cites_collection.insert(edge_doc)
            logger.debug(f"Created citation edge: {citing_paper_id} -> {cited_paper_id}")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to create citation edge: {e}")
            raise

    def create_authorship_edge(
        self,
        paper_id: str,
        author_key: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create an authorship edge between a paper and an author (idempotent).

        Args:
            paper_id: Paper document ID
            author_key: Author document key
            metadata: Additional edge metadata (e.g., author position)

        Returns:
            Edge document key
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.authored_by_collection)

            from_vertex = f"{self.config.papers_collection}/{paper_id}"
            to_vertex = f"{self.config.authors_collection}/{author_key}"

            # Check if edge already exists
            existing = collection.find({"_from": from_vertex, "_to": to_vertex}, limit=1)
            for edge in existing:
                logger.debug(f"Authorship edge already exists: {paper_id} -> {author_key}")
                return edge["_key"]

            # Create new edge
            edge_doc = {
                "_from": from_vertex,
                "_to": to_vertex,
                "metadata": metadata or {},
            }

            result = collection.insert(edge_doc)
            logger.debug(f"Created authorship edge: {paper_id} -> {author_key}")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to create authorship edge: {e}")
            raise

    def create_concept_edge(
        self,
        paper_id: str,
        concept_key: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create an edge linking a paper to a concept (idempotent).

        Args:
            paper_id: Paper document ID
            concept_key: Concept document key
            metadata: Additional edge metadata

        Returns:
            Edge document key
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.references_concept_collection)

            from_vertex = f"{self.config.papers_collection}/{paper_id}"
            to_vertex = f"{self.config.concepts_collection}/{concept_key}"

            # Check if edge already exists
            existing = collection.find({"_from": from_vertex, "_to": to_vertex}, limit=1)
            for edge in existing:
                logger.debug(f"Concept edge already exists: {paper_id} -> {concept_key}")
                return edge["_key"]

            # Create new edge
            edge_doc = {
                "_from": from_vertex,
                "_to": to_vertex,
                "metadata": metadata or {},
            }

            result = collection.insert(edge_doc)
            logger.debug(f"Created concept edge: {paper_id} -> {concept_key}")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to create concept edge: {e}")
            raise

    def create_dataset_edge(
        self,
        paper_id: str,
        dataset_key: str,
        relationship_type: str = "uses",
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create an edge linking a paper to a dataset (idempotent).

        Args:
            paper_id: Paper document ID
            dataset_key: Dataset document key
            relationship_type: Type of relationship (uses, creates, evaluates_on)
            metadata: Additional edge metadata

        Returns:
            Edge document key
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.uses_dataset_collection)

            from_vertex = f"{self.config.papers_collection}/{paper_id}"
            to_vertex = f"{self.config.datasets_collection}/{dataset_key}"

            # Check if edge already exists
            existing = collection.find({"_from": from_vertex, "_to": to_vertex}, limit=1)
            for edge in existing:
                logger.debug(f"Dataset edge already exists: {paper_id} -> {dataset_key}")
                return edge["_key"]

            # Create new edge
            edge_doc = {
                "_from": from_vertex,
                "_to": to_vertex,
                "relationship_type": relationship_type,
                "metadata": metadata or {},
            }

            result = collection.insert(edge_doc)
            logger.debug(f"Created dataset edge: {paper_id} -> {dataset_key} ({relationship_type})")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to create dataset edge: {e}")
            raise

    def create_code_edge(
        self,
        paper_id: str,
        code_key: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create an edge linking a paper to source code (idempotent).

        Args:
            paper_id: Paper document ID
            code_key: Source code document key
            metadata: Additional edge metadata

        Returns:
            Edge document key
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.provides_code_collection)

            from_vertex = f"{self.config.papers_collection}/{paper_id}"
            to_vertex = f"{self.config.source_code_collection}/{code_key}"

            # Check if edge already exists
            existing = collection.find({"_from": from_vertex, "_to": to_vertex}, limit=1)
            for edge in existing:
                logger.debug(f"Code edge already exists: {paper_id} -> {code_key}")
                return edge["_key"]

            # Create new edge
            edge_doc = {
                "_from": from_vertex,
                "_to": to_vertex,
                "metadata": metadata or {},
            }

            result = collection.insert(edge_doc)
            logger.debug(f"Created code edge: {paper_id} -> {code_key}")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to create code edge: {e}")
            raise

    def create_concept_relation_edge(
        self,
        from_concept_key: str,
        to_concept_key: str,
        relationship_type: str = "related",
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create an edge between two concepts (idempotent).

        Args:
            from_concept_key: Source concept key
            to_concept_key: Target concept key
            relationship_type: Type of relationship (related, part_of, similar, opposite)
            metadata: Additional edge metadata

        Returns:
            Edge document key
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.concept_related_collection)

            from_vertex = f"{self.config.concepts_collection}/{from_concept_key}"
            to_vertex = f"{self.config.concepts_collection}/{to_concept_key}"

            # Check if edge already exists
            existing = collection.find({"_from": from_vertex, "_to": to_vertex}, limit=1)
            for edge in existing:
                logger.debug(f"Concept relation edge already exists: {from_concept_key} -> {to_concept_key}")
                return edge["_key"]

            # Create new edge
            edge_doc = {
                "_from": from_vertex,
                "_to": to_vertex,
                "relationship_type": relationship_type,
                "metadata": metadata or {},
            }

            result = collection.insert(edge_doc)
            logger.debug(f"Created concept relation edge: {from_concept_key} -> {to_concept_key} ({relationship_type})")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to create concept relation edge: {e}")
            raise

    def create_paper_relation_edge(
        self,
        from_paper_id: str,
        to_paper_id: str,
        relationship_type: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create a relationship edge between two papers (idempotent).

        Args:
            from_paper_id: Source paper ID
            to_paper_id: Target paper ID
            relationship_type: Type of relationship (contradicts, builds_upon, extends, refutes)
            metadata: Additional edge metadata (confidence, evidence, etc.)

        Returns:
            Edge document key
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            # Select collection based on relationship type
            collection_map = {
                "contradicts": self.config.contradicts_collection,
                "refutes": self.config.contradicts_collection,
                "builds_upon": self.config.builds_upon_collection,
                "extends": self.config.builds_upon_collection,
                "improves": self.config.builds_upon_collection,
            }

            collection_name = collection_map.get(relationship_type, self.config.related_to_collection)
            collection = self.db.collection(collection_name)

            from_vertex = f"{self.config.papers_collection}/{from_paper_id}"
            to_vertex = f"{self.config.papers_collection}/{to_paper_id}"

            # Check if edge already exists
            existing = collection.find({"_from": from_vertex, "_to": to_vertex}, limit=1)
            for edge in existing:
                logger.debug(f"Paper relation edge already exists: {from_paper_id} -> {to_paper_id}")
                return edge["_key"]

            # Create new edge
            edge_doc = {
                "_from": from_vertex,
                "_to": to_vertex,
                "relationship_type": relationship_type,
                "metadata": metadata or {},
            }

            result = collection.insert(edge_doc)
            logger.debug(f"Created paper relation edge: {from_paper_id} -> {to_paper_id} ({relationship_type})")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to create paper relation edge: {e}")
            raise

    def create_reference_edge(
        self,
        paper_id: str,
        reference_key: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create an edge linking a paper to a reference (idempotent).

        Args:
            paper_id: Paper document ID
            reference_key: Reference document key
            metadata: Additional edge metadata

        Returns:
            Edge document key
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.cites_reference_collection)

            from_vertex = f"{self.config.papers_collection}/{paper_id}"
            to_vertex = f"{self.config.references_collection}/{reference_key}"

            # Check if edge already exists
            existing = collection.find({"_from": from_vertex, "_to": to_vertex}, limit=1)
            for edge in existing:
                logger.debug(f"Reference edge already exists: {paper_id} -> {reference_key}")
                return edge["_key"]

            # Create new edge
            edge_doc = {
                "_from": from_vertex,
                "_to": to_vertex,
                "metadata": metadata or {},
            }

            result = collection.insert(edge_doc)
            logger.debug(f"Created reference edge: {paper_id} -> {reference_key}")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to create reference edge: {e}")
            raise

    def build_citation_network(self, paper: Paper) -> Dict[str, int]:
        """
        Build basic citation network for a paper (paper node + authors).

        This method:
        1. Inserts the paper node (detects and upgrades placeholders)
        2. Creates author nodes and authorship edges

        Note: Citations are handled separately in GraphIngestStage using extracted references
        from ReferenceExtractionStage output in the pipeline context.

        Args:
            paper: Paper document

        Returns:
            Statistics dict with counts of created nodes and edges
        """
        stats = {
            "papers": 0,
            "authors": 0,
            "citations": 0,
            "authorships": 0,
        }

        try:
            # Insert paper node (will upgrade placeholder if exists)
            paper_key = self.insert_paper(paper, is_placeholder=False)
            stats["papers"] = 1

            # Create author nodes and authorship edges
            for idx, author_name in enumerate(paper.authors):
                author_key = self.insert_author(author_name)
                self.create_authorship_edge(
                    paper_id=paper_key,
                    author_key=author_key,
                    metadata={"position": idx}
                )
                stats["authors"] += 1
                stats["authorships"] += 1

            logger.info(f"Built citation network for paper {paper.id}: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Failed to build citation network for paper {paper.id}: {e}")
            raise

    def get_paper(self, paper_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve a paper by its ID.

        Args:
            paper_id: Paper document key

        Returns:
            Paper document or None if not found
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.papers_collection)
            return collection.get(paper_id)
        except Exception as e:
            logger.error(f"Failed to get paper {paper_id}: {e}")
            return None

    def get_citations_for_paper(self, paper_id: str, direction: str = "outbound", limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Get all citations for a paper.

        Args:
            paper_id: Paper document key
            direction: "outbound" (papers this paper cites) or "inbound" (papers citing this paper)
            limit: Maximum number of results (None for all)

        Returns:
            List of cited/citing papers
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            if direction == "outbound":
                # Papers this paper cites
                aql = """
                FOR v, e IN 1..1 OUTBOUND @start_vertex @@edge_collection
                    LIMIT @limit
                    RETURN v
                """
            else:
                # Papers citing this paper
                aql = """
                FOR v, e IN 1..1 INBOUND @start_vertex @@edge_collection
                    LIMIT @limit
                    RETURN v
                """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{paper_id}",
                "@edge_collection": self.config.cites_collection,
                "limit": limit if limit is not None else 10000,  # Large default if no limit
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            logger.debug(f"Found {len(results)} {direction} citations for paper {paper_id}")
            return results

        except Exception as e:
            logger.error(f"Failed to get citations for paper {paper_id}: {e}")
            return []

    def get_paper_by_id(self, paper_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a paper by its ArXiv ID or document key.

        Args:
            paper_id: ArXiv ID (e.g., "2405.06211") or document key

        Returns:
            Paper document or None if not found
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            # First try as ArXiv ID
            aql = """
            FOR paper IN @@collection
                FILTER paper.arxiv_id == @arxiv_id
                LIMIT 1
                RETURN paper
            """

            bind_vars = {
                "@collection": self.config.papers_collection,
                "arxiv_id": paper_id,
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            if results:
                logger.debug(f"Found paper by ArXiv ID: {paper_id}")
                return results[0]

            # Fallback: try as document key
            try:
                paper = self.papers_collection.get(paper_id)
                if paper:
                    logger.debug(f"Found paper by document key: {paper_id}")
                    return paper
            except Exception:
                pass

            logger.debug(f"Paper not found: {paper_id}")
            return None

        except Exception as e:
            logger.error(f"Failed to get paper by ID {paper_id}: {e}")
            return None

    def get_papers_by_title_substring(self, title_substring: str, limit: int = 5) -> List[Dict[str, Any]]:
        """
        Search for papers by title substring (case-insensitive).

        Args:
            title_substring: Substring to search for in paper titles
            limit: Maximum number of results

        Returns:
            List of matching papers
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            aql = """
            FOR paper IN @@collection
                FILTER LOWER(paper.title) LIKE CONCAT('%', LOWER(@substring), '%')
                LIMIT @limit
                RETURN paper
            """

            bind_vars = {
                "@collection": self.config.papers_collection,
                "substring": title_substring,
                "limit": limit,
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            logger.debug(f"Found {len(results)} papers matching title substring: '{title_substring}'")
            return results

        except Exception as e:
            logger.error(f"Failed to search papers by title substring '{title_substring}': {e}")
            return []

    def get_papers_by_author(self, author_name: str) -> List[Dict[str, Any]]:
        """
        Get all papers by an author.

        Args:
            author_name: Author's name

        Returns:
            List of papers authored by this person
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            author_key = author_name.lower().replace(" ", "_")

            aql = """
            FOR v, e IN 1..1 INBOUND @author_vertex @@edge_collection
                RETURN v
            """

            bind_vars = {
                "author_vertex": f"{self.config.authors_collection}/{author_key}",
                "@edge_collection": self.config.authored_by_collection,
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            logger.debug(f"Found {len(results)} papers by author {author_name}")
            return results

        except Exception as e:
            logger.error(f"Failed to get papers by author {author_name}: {e}")
            return []

    def find_citation_path(
        self,
        from_paper_id: str,
        to_paper_id: str,
        max_depth: int = 5
    ) -> List[List[Dict[str, Any]]]:
        """
        Find citation paths between two papers.

        Args:
            from_paper_id: Source paper ID
            to_paper_id: Target paper ID
            max_depth: Maximum path length to search

        Returns:
            List of paths (each path is a list of paper documents)
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            aql = """
            FOR v, e, p IN 1..@max_depth OUTBOUND @start_vertex @@edge_collection
                FILTER v._key == @target_key
                RETURN p.vertices
            """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{from_paper_id}",
                "target_key": to_paper_id,
                "max_depth": max_depth,
                "@edge_collection": self.config.cites_collection,
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            paths = list(cursor)

            logger.debug(f"Found {len(paths)} citation paths from {from_paper_id} to {to_paper_id}")
            return paths

        except Exception as e:
            logger.error(f"Failed to find citation path: {e}")
            return []

    def get_related_papers(
        self,
        paper_id: str,
        max_depth: int = 2,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Get papers related through citations (co-citation and bibliographic coupling).

        Args:
            paper_id: Source paper ID
            max_depth: How many hops to traverse
            limit: Maximum number of results

        Returns:
            List of related papers with relevance scores
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            # Find papers that are cited by similar papers (co-citation)
            # and papers that cite similar papers (bibliographic coupling)
            aql = """
            FOR v, e, p IN 1..@max_depth ANY @start_vertex @@edge_collection
                FILTER v._key != @paper_id
                COLLECT paper = v WITH COUNT INTO count
                SORT count DESC
                LIMIT @limit
                RETURN {paper: paper, relevance: count}
            """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{paper_id}",
                "paper_id": paper_id,
                "max_depth": max_depth,
                "limit": limit,
                "@edge_collection": self.config.cites_collection,
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            logger.debug(f"Found {len(results)} related papers for {paper_id}")
            return results

        except Exception as e:
            logger.error(f"Failed to get related papers: {e}")
            return []

    def get_papers_by_concept(
        self,
        concept_name: str,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Get all papers that reference a specific concept.

        Args:
            concept_name: Name of the concept
            limit: Maximum number of results

        Returns:
            List of papers referencing this concept
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            concept_key = concept_name.lower().replace(" ", "_")

            aql = """
            FOR v, e IN 1..1 INBOUND @concept_vertex @@edge_collection
                LIMIT @limit
                RETURN v
            """

            bind_vars = {
                "concept_vertex": f"{self.config.concepts_collection}/{concept_key}",
                "@edge_collection": self.config.references_concept_collection,
                "limit": limit
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            logger.debug(f"Found {len(results)} papers referencing concept {concept_name}")
            return results

        except Exception as e:
            logger.error(f"Failed to get papers by concept {concept_name}: {e}")
            return []

    def search_concepts(
        self,
        query: str,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Search for concepts by name (partial match).

        Args:
            query: Search query
            limit: Maximum number of results

        Returns:
            List of matching concept nodes
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.concepts_collection)

            # Simple search using LIKE for partial matching
            aql = """
            FOR concept IN @@collection
                FILTER LOWER(concept.name) LIKE CONCAT('%', LOWER(@query), '%')
                LIMIT @limit
                RETURN concept
            """

            bind_vars = {
                "@collection": self.config.concepts_collection,
                "query": query,
                "limit": limit
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            logger.debug(f"Found {len(results)} concepts matching '{query}'")
            return results

        except Exception as e:
            logger.error(f"Failed to search concepts: {e}")
            return []

    def get_paper_datasets(
        self,
        paper_id: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Get all datasets used by a paper.

        Args:
            paper_id: Paper document key
            limit: Maximum number of results

        Returns:
            List of dataset documents with relationship metadata
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            aql = """
            FOR v, e IN 1..1 OUTBOUND @start_vertex @@edge_collection
                LIMIT @limit
                RETURN {
                    dataset: v,
                    relationship_type: e.relationship_type,
                    extraction_method: e.metadata.extraction_method
                }
            """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{paper_id}",
                "@edge_collection": self.config.uses_dataset_collection,
                "limit": limit
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            return list(cursor)

        except Exception as e:
            logger.error(f"Failed to get datasets for paper {paper_id}: {e}")
            return []

    def get_paper_code(
        self,
        paper_id: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Get all source code repositories associated with a paper.

        Args:
            paper_id: Paper document key
            limit: Maximum number of results

        Returns:
            List of source code documents
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            aql = """
            FOR v, e IN 1..1 OUTBOUND @start_vertex @@edge_collection
                LIMIT @limit
                RETURN v
            """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{paper_id}",
                "@edge_collection": self.config.provides_code_collection,
                "limit": limit
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            return list(cursor)

        except Exception as e:
            logger.error(f"Failed to get code for paper {paper_id}: {e}")
            return []

    def get_paper_references(
        self,
        paper_id: str,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get all bibliographic references cited by a paper.

        Args:
            paper_id: Paper document key
            limit: Maximum number of results

        Returns:
            List of reference documents
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            aql = """
            FOR v, e IN 1..1 OUTBOUND @start_vertex @@edge_collection
                LIMIT @limit
                RETURN v
            """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{paper_id}",
                "@edge_collection": self.config.cites_reference_collection,
                "limit": limit
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            return list(cursor)

        except Exception as e:
            logger.error(f"Failed to get references for paper {paper_id}: {e}")
            return []

    def get_concept_relationships(
        self,
        concept_key: str,
        relationship_type: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Get concepts related to a given concept.

        Args:
            concept_key: Concept document key
            relationship_type: Optional filter for relationship type (related, part_of, similar, opposite)
            limit: Maximum number of results

        Returns:
            List of related concepts with relationship metadata
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            if relationship_type:
                aql = """
                FOR v, e IN 1..1 OUTBOUND @start_vertex @@edge_collection
                    FILTER e.relationship_type == @rel_type
                    LIMIT @limit
                    RETURN {
                        concept: v,
                        relationship_type: e.relationship_type,
                        source_paper: e.metadata.source_paper
                    }
                """
                bind_vars = {
                    "start_vertex": f"{self.config.concepts_collection}/{concept_key}",
                    "@edge_collection": self.config.concept_related_collection,
                    "rel_type": relationship_type,
                    "limit": limit
                }
            else:
                aql = """
                FOR v, e IN 1..1 OUTBOUND @start_vertex @@edge_collection
                    LIMIT @limit
                    RETURN {
                        concept: v,
                        relationship_type: e.relationship_type,
                        source_paper: e.metadata.source_paper
                    }
                """
                bind_vars = {
                    "start_vertex": f"{self.config.concepts_collection}/{concept_key}",
                    "@edge_collection": self.config.concept_related_collection,
                    "limit": limit
                }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            return list(cursor)

        except Exception as e:
            logger.error(f"Failed to get concept relationships for {concept_key}: {e}")
            return []

    def get_papers_contradicting(
        self,
        paper_id: str,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Get papers that contradict or refute a given paper.

        Args:
            paper_id: Paper document key
            limit: Maximum number of results

        Returns:
            List of contradicting papers with relationship metadata
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            # Get both inbound and outbound contradicts edges
            aql = """
            LET outbound_papers = (
                FOR v, e IN 1..1 OUTBOUND @start_vertex @@edge_collection
                    RETURN {
                        paper: v,
                        relationship_type: e.relationship_type,
                        direction: "this paper contradicts"
                    }
            )
            LET inbound_papers = (
                FOR v, e IN 1..1 INBOUND @start_vertex @@edge_collection
                    RETURN {
                        paper: v,
                        relationship_type: e.relationship_type,
                        direction: "contradicted by this paper"
                    }
            )
            FOR result IN UNION(outbound_papers, inbound_papers)
                LIMIT @limit
                RETURN result
            """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{paper_id}",
                "@edge_collection": self.config.contradicts_collection,
                "limit": limit
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            return list(cursor)

        except Exception as e:
            logger.error(f"Failed to get contradicting papers for {paper_id}: {e}")
            return []

    def get_papers_building_upon(
        self,
        paper_id: str,
        direction: str = "both",
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Get papers that build upon a given paper or papers this paper builds upon.

        Args:
            paper_id: Paper document key
            direction: "outbound" (this builds upon), "inbound" (builds upon this), or "both"
            limit: Maximum number of results

        Returns:
            List of papers with relationship metadata
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            if direction == "outbound":
                aql = """
                FOR v, e IN 1..1 OUTBOUND @start_vertex @@edge_collection
                    LIMIT @limit
                    RETURN {
                        paper: v,
                        relationship_type: e.relationship_type
                    }
                """
            elif direction == "inbound":
                aql = """
                FOR v, e IN 1..1 INBOUND @start_vertex @@edge_collection
                    LIMIT @limit
                    RETURN {
                        paper: v,
                        relationship_type: e.relationship_type
                    }
                """
            else:  # both
                aql = """
                LET outbound_papers = (
                    FOR v, e IN 1..1 OUTBOUND @start_vertex @@edge_collection
                        RETURN {
                            paper: v,
                            relationship_type: e.relationship_type,
                            direction: "builds upon"
                        }
                )
                LET inbound_papers = (
                    FOR v, e IN 1..1 INBOUND @start_vertex @@edge_collection
                        RETURN {
                            paper: v,
                            relationship_type: e.relationship_type,
                            direction: "built upon by"
                        }
                )
                FOR result IN UNION_DISTINCT(outbound_papers, inbound_papers)
                    LIMIT @limit
                    RETURN result
                """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{paper_id}",
                "@edge_collection": self.config.builds_upon_collection,
                "limit": limit
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            return list(cursor)

        except Exception as e:
            logger.error(f"Failed to get build-upon papers for {paper_id}: {e}")
            return []

    def get_papers_by_dataset(
        self,
        dataset_name: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Find papers that use a specific dataset.

        Args:
            dataset_name: Dataset name
            limit: Maximum number of results

        Returns:
            List of papers with usage metadata
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            # Find dataset node, then traverse to papers
            aql = """
            LET dataset_key = (
                FOR d IN @@datasets_collection
                    FILTER LOWER(d.name) == LOWER(@dataset_name)
                    LIMIT 1
                    RETURN d._key
            )[0]

            FOR paper IN 1..1 INBOUND CONCAT(@datasets_collection, '/', dataset_key) @@edge_collection
                LIMIT @limit
                RETURN paper
            """

            bind_vars = {
                "dataset_name": dataset_name,
                "@datasets_collection": self.config.datasets_collection,
                "datasets_collection": self.config.datasets_collection,
                "@edge_collection": self.config.uses_dataset_collection,
                "limit": limit
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            return list(cursor)

        except Exception as e:
            logger.error(f"Failed to get papers by dataset {dataset_name}: {e}")
            return []

    def get_concept_graph(
        self,
        paper_id: str,
        max_depth: int = 2
    ) -> Dict[str, Any]:
        """
        Get the concept graph for a paper, including related concepts.

        Args:
            paper_id: Paper document key
            max_depth: Maximum depth for concept relationship traversal

        Returns:
            Graph structure with concepts and relationships
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            # Get paper's direct concepts, then traverse relationships
            aql = """
            LET paper_concepts = (
                FOR concept IN 1..1 OUTBOUND @start_vertex @@paper_concept_edge
                    RETURN {
                        key: concept._key,
                        label: concept.label,
                        description: concept.description,
                        type: concept.type
                    }
            )

            LET concept_relationships = (
                FOR start_concept IN paper_concepts
                    FOR related_concept, edge IN 1..@max_depth OUTBOUND
                        CONCAT(@concepts_collection, '/', start_concept.key) @@concept_relation_edge
                        RETURN {
                            from: start_concept.key,
                            to: related_concept._key,
                            relationship_type: edge.relationship_type,
                            related_concept: {
                                key: related_concept._key,
                                label: related_concept.label,
                                description: related_concept.description,
                                type: related_concept.type
                            }
                        }
            )

            RETURN {
                paper_id: @paper_id,
                direct_concepts: paper_concepts,
                relationships: concept_relationships
            }
            """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{paper_id}",
                "paper_id": paper_id,
                "@paper_concept_edge": self.config.references_concept_collection,
                "@concept_relation_edge": self.config.concept_related_collection,
                "concepts_collection": self.config.concepts_collection,
                "max_depth": max_depth
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)
            return results[0] if results else {"paper_id": paper_id, "direct_concepts": [], "relationships": []}

        except Exception as e:
            logger.error(f"Failed to get concept graph for paper {paper_id}: {e}")
            return {"paper_id": paper_id, "direct_concepts": [], "relationships": [], "error": str(e)}

    def close(self) -> None:
        """Close database connection and cleanup resources."""
        try:
            if self.client:
                self.client.close()
                logger.info("ArangoDB connection closed")
        except Exception as e:
            logger.warning(f"Error closing ArangoDB connection: {e}")