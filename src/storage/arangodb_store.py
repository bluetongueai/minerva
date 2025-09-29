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
from src.types.documents.paper import Paper, Reference
from src.logger import get_logger

logger = get_logger(__name__)


class ArangoDBGraphStore:
    """
    ArangoDB-based graph store for managing knowledge graphs of academic papers.

    This store manages:
    - Paper nodes (documents)
    - Author nodes
    - Concept nodes
    - Citation edges (paper -> paper)
    - Authorship edges (paper -> author)
    - Concept reference edges (paper -> concept)
    - Related paper edges (paper -> paper)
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

    def insert_paper(self, paper: Paper) -> str:
        """
        Insert or update a paper node into the graph (idempotent).

        Args:
            paper: Paper document to insert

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
                "authors": paper.authors,
                "abstract": abstract,
                "published_date": paper.published_date,
                "categories": paper.categories,
                "content": paper.content,
                "metadata": paper.metadata,
            }

            # Upsert paper (insert or update)
            if collection.has(paper.id):
                collection.update({"_key": paper.id}, paper_doc)
                logger.debug(f"Updated paper node: {paper.id}")
            else:
                result = collection.insert(paper_doc)
                logger.debug(f"Inserted paper node: {result['_key']}")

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

    def insert_concept(self, concept_name: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        """
        Insert or get a concept node.

        Args:
            concept_name: Name of the concept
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

            # Check if concept exists
            if collection.has(concept_key):
                return concept_key

            # Insert new concept
            concept_doc = {
                "_key": concept_key,
                "name": concept_name,
                "metadata": metadata or {},
            }

            result = collection.insert(concept_doc, overwrite=False)
            logger.debug(f"Inserted concept node: {concept_name}")

            return result["_key"]

        except Exception as e:
            logger.error(f"Failed to insert concept {concept_name}: {e}")
            raise

    def create_citation_edge(
        self,
        citing_paper_id: str,
        cited_paper_id: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create a citation edge between two papers (idempotent).

        Args:
            citing_paper_id: ID of the paper that cites
            cited_paper_id: ID of the paper being cited
            metadata: Additional edge metadata

        Returns:
            Edge document key
        """
        if not self.db:
            raise RuntimeError("Database connection not established")

        try:
            collection = self.db.collection(self.config.cites_collection)

            from_vertex = f"{self.config.papers_collection}/{citing_paper_id}"
            to_vertex = f"{self.config.papers_collection}/{cited_paper_id}"

            # Check if edge already exists
            existing = collection.find({"_from": from_vertex, "_to": to_vertex}, limit=1)
            for edge in existing:
                logger.debug(f"Citation edge already exists: {citing_paper_id} -> {cited_paper_id}")
                return edge["_key"]

            # Create new edge
            edge_doc = {
                "_from": from_vertex,
                "_to": to_vertex,
                "metadata": metadata or {},
            }

            result = collection.insert(edge_doc)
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

    def build_citation_network(self, paper: Paper) -> Dict[str, int]:
        """
        Build citation network for a paper from its extracted references.

        This method:
        1. Inserts the paper node
        2. Creates author nodes and authorship edges
        3. Creates citation edges to referenced papers (if they exist in the graph)

        Args:
            paper: Paper with extracted references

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
            # Insert paper node
            paper_key = self.insert_paper(paper)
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

            # Create citation edges for references
            papers_collection = self.db.collection(self.config.papers_collection)

            for reference in paper.references:
                # Try to find the referenced paper by arxiv_id
                if reference.arxiv_id:
                    try:
                        # Check if referenced paper exists
                        referenced_papers = papers_collection.find(
                            {"arxiv_id": reference.arxiv_id},
                            limit=1
                        )

                        for ref_paper in referenced_papers:
                            self.create_citation_edge(
                                citing_paper_id=paper_key,
                                cited_paper_id=ref_paper["_key"],
                                metadata={
                                    "reference_title": reference.title,
                                    "reference_year": reference.year,
                                }
                            )
                            stats["citations"] += 1
                            break
                    except Exception as e:
                        logger.debug(f"Referenced paper not found: {reference.arxiv_id}")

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

    def get_citations_for_paper(self, paper_id: str, direction: str = "outbound") -> List[Dict[str, Any]]:
        """
        Get all citations for a paper.

        Args:
            paper_id: Paper document key
            direction: "outbound" (papers this paper cites) or "inbound" (papers citing this paper)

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
                    RETURN v
                """
            else:
                # Papers citing this paper
                aql = """
                FOR v, e IN 1..1 INBOUND @start_vertex @@edge_collection
                    RETURN v
                """

            bind_vars = {
                "start_vertex": f"{self.config.papers_collection}/{paper_id}",
                "@edge_collection": self.config.cites_collection,
            }

            cursor = self.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            logger.debug(f"Found {len(results)} {direction} citations for paper {paper_id}")
            return results

        except Exception as e:
            logger.error(f"Failed to get citations for paper {paper_id}: {e}")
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

    def close(self) -> None:
        """Close database connection and cleanup resources."""
        try:
            if self.client:
                self.client.close()
                logger.info("ArangoDB connection closed")
        except Exception as e:
            logger.warning(f"Error closing ArangoDB connection: {e}")