"""
Hybrid search service combining vector similarity and knowledge graph retrieval.

This module implements intelligent query routing and result fusion to create a
unified hybrid retrieval system that leverages both semantic embeddings and
graph structure for improved search relevance.
"""

import asyncio
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple

from src.storage.chromadb_store import ChromaDBStore
from src.storage.arangodb_store import ArangoDBGraphStore
from src.storage.embedder import DocumentEmbedder
from src.types.document import Document
from src.search.query_expansion import QueryExpansionService
from src.clients.base_client import LLMClient
from src.logger import get_logger

logger = get_logger(__name__)


class QueryType(str, Enum):
    """Classification of query types for routing strategy."""

    SEMANTIC = "semantic"  # Pure content-based queries (e.g., "explain transformers")
    RELATIONAL = "relational"  # Graph-based queries (e.g., "papers citing X", "authors of Y")
    HYBRID = "hybrid"  # Queries benefiting from both approaches
    CONCEPTUAL = "conceptual"  # Topic/concept-based queries (e.g., "papers about attention")


@dataclass
class HybridSearchResult:
    """
    Unified search result combining vector and graph sources.

    Attributes:
        document: The retrieved document
        score: Normalized relevance score (0-1)
        source: Which system found this result ("vector", "graph", "both")
        vector_rank: Rank from vector search (None if not from vector)
        graph_rank: Rank from graph search (None if not from graph)
        graph_relevance: Graph-specific relevance score
        metadata: Additional metadata about retrieval
    """
    document: Document
    score: float
    source: str  # "vector", "graph", or "both"
    vector_rank: Optional[int] = None
    graph_rank: Optional[int] = None
    graph_relevance: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class QueryClassifier:
    """Classifies queries to determine optimal retrieval strategy."""

    # Keywords indicating relational queries
    RELATIONAL_KEYWORDS = {
        "cite", "cites", "citing", "cited", "references", "referenced",
        "author", "authors", "wrote", "written by",
        "related to", "similar papers", "connection", "path",
        "builds on", "based on", "extends",
        "influence", "influences", "influenced", "inspired", "inspires", "inspired by"
    }

    # Keywords indicating conceptual queries
    CONCEPTUAL_KEYWORDS = {
        "about", "topic", "concept", "field", "area",
        "papers on", "research in", "work on",
        "studies about", "focuses on"
    }

    # Keywords indicating content queries (what/which/list + noun = asking about content)
    CONTENT_QUERY_KEYWORDS = {
        "what", "which", "list", "name", "identify", "find",
        "datasets", "models", "methods", "techniques", "approaches",
        "mentioned", "described", "used", "discussed", "evaluated"
    }

    @staticmethod
    def classify(query: str) -> QueryType:
        """
        Classify query type based on linguistic patterns.

        Args:
            query: User query string

        Returns:
            QueryType enum value
        """
        query_lower = query.lower()

        # Check for relational patterns
        has_relational = any(keyword in query_lower for keyword in QueryClassifier.RELATIONAL_KEYWORDS)

        # Check for conceptual patterns
        has_conceptual = any(keyword in query_lower for keyword in QueryClassifier.CONCEPTUAL_KEYWORDS)

        # Check for author mentions (capitalized names)
        has_author_mention = bool(re.search(r'\b[A-Z][a-z]+\s+[A-Z][a-z]+\b', query))

        # Check for ArXiv ID mentions
        has_arxiv_id = bool(re.search(r'\d{4}\.\d{4,5}', query))

        # Check for content query patterns (what/which/list + datasets/models/etc)
        has_content_query = any(keyword in query_lower for keyword in QueryClassifier.CONTENT_QUERY_KEYWORDS)

        # Classification logic
        if has_arxiv_id or (has_relational and (has_author_mention or "paper" in query_lower)):
            return QueryType.RELATIONAL
        elif has_relational and has_content_query:
            # Content about citations (e.g., "what datasets are cited") → semantic search
            # Not relationships (e.g., "papers citing X") → graph search
            return QueryType.SEMANTIC
        elif has_conceptual and not has_relational:
            return QueryType.CONCEPTUAL
        elif has_relational:
            return QueryType.HYBRID
        else:
            return QueryType.SEMANTIC


class ResultFusion:
    """Implements result fusion algorithms for combining multiple rankings."""

    @staticmethod
    def reciprocal_rank_fusion(
        rankings: List[List[Tuple[str, Any]]],
        k: int = 60
    ) -> List[Tuple[str, float]]:
        """
        Reciprocal Rank Fusion (RRF) algorithm.

        RRF Score = sum(1 / (k + rank_i)) for all rankings where item appears

        Args:
            rankings: List of ranked results, each as [(doc_id, data), ...]
            k: Constant for rank normalization (default 60)

        Returns:
            Fused ranking as [(doc_id, rrf_score), ...] sorted by score descending
        """
        rrf_scores: Dict[str, float] = {}
        doc_data: Dict[str, Any] = {}

        for ranking in rankings:
            for rank, (doc_id, data) in enumerate(ranking, start=1):
                rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (k + rank))
                doc_data[doc_id] = data  # Store data from any ranking

        # Sort by score descending
        fused = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)

        return fused

    @staticmethod
    def weighted_fusion(
        vector_results: List[Tuple[str, float]],
        graph_results: List[Tuple[str, float]],
        vector_weight: float = 0.6,
        graph_weight: float = 0.4
    ) -> List[Tuple[str, float]]:
        """
        Simple weighted score fusion.

        Args:
            vector_results: Vector search results as [(doc_id, score), ...]
            graph_results: Graph search results as [(doc_id, score), ...]
            vector_weight: Weight for vector scores
            graph_weight: Weight for graph scores

        Returns:
            Fused ranking as [(doc_id, weighted_score), ...]
        """
        fused_scores: Dict[str, float] = {}

        # Normalize weights
        total_weight = vector_weight + graph_weight
        vector_weight /= total_weight
        graph_weight /= total_weight

        # Add vector scores
        for doc_id, score in vector_results:
            fused_scores[doc_id] = vector_weight * score

        # Add graph scores
        for doc_id, score in graph_results:
            fused_scores[doc_id] = fused_scores.get(doc_id, 0.0) + (graph_weight * score)

        # Sort by score descending
        fused = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)

        return fused


class HybridSearchService:
    """
    Unified search service combining vector similarity and knowledge graph retrieval.

    This service intelligently routes queries to appropriate retrieval systems,
    executes parallel searches, and fuses results using advanced ranking algorithms.
    """

    def __init__(
        self,
        vector_store: ChromaDBStore,
        embedder: DocumentEmbedder,
        graph_store: Optional[ArangoDBGraphStore] = None,
        llm_client: Optional[LLMClient] = None,
        default_n_results: int = 10,
        fusion_method: str = "rrf",  # "rrf" or "weighted"
        enable_query_expansion: bool = True  # Enable query expansion
    ):
        """
        Initialize hybrid search service.

        Args:
            vector_store: ChromaDB vector store
            embedder: Document embedder for query embedding
            graph_store: ArangoDB graph store (optional)
            llm_client: LLM client for query expansion (optional)
            default_n_results: Default number of results to return
            fusion_method: Result fusion method ("rrf" or "weighted")
            enable_query_expansion: Whether to enable LLM-based query expansion
        """
        self.vector_store = vector_store
        self.embedder = embedder
        self.graph_store = graph_store
        self.default_n_results = default_n_results
        self.fusion_method = fusion_method
        self.classifier = QueryClassifier()
        self.fusion = ResultFusion()

        # Initialize query expansion service
        self.query_expander = QueryExpansionService(
            llm_client=llm_client,
            max_queries=5,
            min_weight=0.3,
            enabled=enable_query_expansion
        )

        logger.info(
            f"Initialized HybridSearchService with fusion_method={fusion_method}, "
            f"graph_enabled={graph_store is not None}, "
            f"query_expansion={enable_query_expansion}"
        )

    async def search(
        self,
        query: str,
        n_results: Optional[int] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
        query_type: Optional[QueryType] = None,
        vector_weight: float = 0.6,
        graph_weight: float = 0.4,
        use_query_expansion: bool = True
    ) -> List[HybridSearchResult]:
        """
        Perform hybrid search combining vector and graph retrieval.

        Args:
            query: Search query
            n_results: Number of results to return
            metadata_filter: Metadata filters for vector search
            query_type: Override automatic query classification
            vector_weight: Weight for vector results in fusion (0-1)
            graph_weight: Weight for graph results in fusion (0-1)
            use_query_expansion: Whether to use query expansion (default True)

        Returns:
            List of HybridSearchResult objects ranked by relevance
        """
        n_results = n_results or self.default_n_results

        # Check if query expansion should be used
        if use_query_expansion and self.query_expander.enabled:
            logger.info(f"Using query expansion for: {query[:100]}")

            # Expand query and execute multi-query search
            async def search_single(q: str, n: int):
                return await self._search_single(
                    q, n, metadata_filter, query_type,
                    vector_weight, graph_weight
                )

            results = await self.query_expander.expand_and_merge_results(
                user_query=query,
                search_func=search_single,
                context={"metadata_filter": metadata_filter},
                n_results=n_results
            )

            return results
        else:
            # Standard single-query search
            return await self._search_single(
                query, n_results, metadata_filter, query_type,
                vector_weight, graph_weight
            )

    async def _search_single(
        self,
        query: str,
        n_results: int,
        metadata_filter: Optional[Dict[str, Any]],
        query_type: Optional[QueryType],
        vector_weight: float,
        graph_weight: float
    ) -> List[HybridSearchResult]:
        """
        Execute a single search query (used by both direct search and expanded queries).

        Args:
            query: Search query
            n_results: Number of results to return
            metadata_filter: Metadata filters for vector search
            query_type: Override automatic query classification
            vector_weight: Weight for vector results in fusion (0-1)
            graph_weight: Weight for graph results in fusion (0-1)

        Returns:
            List of HybridSearchResult objects ranked by relevance
        """
        # Classify query if not provided
        if query_type is None:
            query_type = self.classifier.classify(query)

        logger.info(f"Hybrid search: query_type={query_type}, n_results={n_results}, metadata_filter={metadata_filter}")

        # If metadata filter is provided, always use vector or hybrid search
        # Graph-only search doesn't support metadata filtering
        if metadata_filter:
            if query_type in (QueryType.HYBRID, QueryType.CONCEPTUAL) and self.graph_store:
                logger.debug("Metadata filter provided, using hybrid search with filter")
                results = await self._hybrid_search(
                    query, n_results, metadata_filter, vector_weight, graph_weight
                )
            else:
                logger.debug("Metadata filter provided, using vector-only search with filter")
                results = await self._vector_only_search(query, n_results, metadata_filter)

            return results

        # Route to appropriate retrieval strategy
        if query_type == QueryType.SEMANTIC:
            results = await self._vector_only_search(query, n_results, metadata_filter)
        elif query_type == QueryType.RELATIONAL and self.graph_store:
            results = await self._graph_only_search(query, n_results)
        elif query_type in (QueryType.HYBRID, QueryType.CONCEPTUAL) and self.graph_store:
            results = await self._hybrid_search(
                query, n_results, metadata_filter, vector_weight, graph_weight
            )
        else:
            # Fallback to vector search if graph unavailable
            logger.debug("Graph store unavailable, falling back to vector-only search")
            results = await self._vector_only_search(query, n_results, metadata_filter)

        return results

    async def _vector_only_search(
        self,
        query: str,
        n_results: int,
        metadata_filter: Optional[Dict[str, Any]] = None
    ) -> List[HybridSearchResult]:
        """Execute vector similarity search only."""
        logger.debug(f"Executing vector-only search for: {query[:100]}")

        # Generate embedding for query
        from src.types.document import Document
        query_doc = Document(id="query", content=query, metadata={})
        embedded_docs = await self.embedder.embed_documents([query_doc])
        query_embedding = embedded_docs[0].embedding if embedded_docs and embedded_docs[0].embedding else None

        if not query_embedding:
            logger.error("Failed to generate query embedding")
            return []

        search_results = self.vector_store.search(
            query_embedding=query_embedding,
            n_results=n_results,
            where=metadata_filter
        )

        results = []
        for idx, result in enumerate(search_results):
            results.append(HybridSearchResult(
                document=result.document,
                score=result.score if result.score else 1.0 - (result.distance / 2.0),
                source="vector",
                vector_rank=idx + 1,
                metadata={"distance": result.distance}
            ))

        logger.info(f"Vector search returned {len(results)} results")
        return results

    async def _graph_only_search(
        self,
        query: str,
        n_results: int
    ) -> List[HybridSearchResult]:
        """Execute graph-based search only."""
        logger.debug(f"Executing graph-only search for: {query[:100]}")

        # Generate query embedding for selecting relevant chunks from graph-identified papers
        query_embedding = None
        try:
            query_doc = Document(id="query", content=query, metadata={})
            embedded_docs = await self.embedder.embed_documents([query_doc])
            query_embedding = embedded_docs[0].embedding
            logger.debug("Generated query embedding for graph chunk selection")
        except Exception as e:
            logger.debug(f"Could not generate query embedding: {e}")

        # Extract entities from query
        arxiv_ids = re.findall(r'\d{4}\.\d{4,5}', query)

        results = []
        seen_ids: Set[str] = set()

        # If query mentions specific paper, get its citations and related papers
        if arxiv_ids:
            for arxiv_id in arxiv_ids[:1]:  # Use first mentioned paper
                # Get papers this cites
                cited_papers = self.graph_store.get_citations_for_paper(arxiv_id, direction="outbound")
                for rank, paper in enumerate(cited_papers[:n_results // 2]):
                    paper_id = paper.get("_key")
                    if paper_id and paper_id not in seen_ids:
                        doc = await self._get_document_from_graph(paper, query_embedding)
                        if doc:
                            results.append(HybridSearchResult(
                                document=doc,
                                score=1.0 - (rank / len(cited_papers)),
                                source="graph",
                                graph_rank=rank + 1,
                                graph_relevance=1.0,
                                metadata={"type": "citation", "arxiv_id": arxiv_id}
                            ))
                            seen_ids.add(paper_id)

                # Get related papers
                related_papers = self.graph_store.get_related_papers(arxiv_id, limit=n_results // 2)
                for rank, related in enumerate(related_papers):
                    paper = related.get("paper", {})
                    paper_id = paper.get("_key")
                    if paper_id and paper_id not in seen_ids:
                        doc = await self._get_document_from_graph(paper, query_embedding)
                        if doc:
                            relevance = related.get("relevance", 1)
                            results.append(HybridSearchResult(
                                document=doc,
                                score=relevance / 10.0,  # Normalize
                                source="graph",
                                graph_rank=rank + 1,
                                graph_relevance=relevance,
                                metadata={"type": "related", "arxiv_id": arxiv_id}
                            ))
                            seen_ids.add(paper_id)

        # Sort by score
        results.sort(key=lambda x: x.score, reverse=True)
        logger.info(f"Graph search returned {len(results)} results")
        return results[:n_results]

    async def _hybrid_search(
        self,
        query: str,
        n_results: int,
        metadata_filter: Optional[Dict[str, Any]],
        vector_weight: float,
        graph_weight: float
    ) -> List[HybridSearchResult]:
        """Execute hybrid search with parallel vector + graph retrieval and fusion."""
        logger.debug(f"Executing hybrid search for: {query[:100]}")

        # Execute both searches in parallel
        vector_task = asyncio.create_task(
            self._execute_vector_search(query, n_results * 2, metadata_filter)
        )
        graph_task = asyncio.create_task(
            self._execute_graph_search(query, n_results * 2)
        )

        vector_results, graph_results = await asyncio.gather(vector_task, graph_task)

        # Fuse results
        if self.fusion_method == "rrf":
            fused = await self._fuse_with_rrf(vector_results, graph_results)
        else:
            fused = await self._fuse_with_weights(
                vector_results, graph_results, vector_weight, graph_weight
            )

        logger.info(
            f"Hybrid search complete: {len(vector_results)} vector + {len(graph_results)} graph "
            f"→ {len(fused)} fused results"
        )

        return fused[:n_results]

    async def _execute_vector_search(
        self,
        query: str,
        n_results: int,
        metadata_filter: Optional[Dict[str, Any]]
    ) -> List[Tuple[str, Document, float, int]]:
        """Execute vector search and return ranked results."""
        # Generate embedding for query
        query_doc = Document(id="query", content=query, metadata={})
        embedded_docs = await self.embedder.embed_documents([query_doc])
        query_embedding = embedded_docs[0].embedding if embedded_docs and embedded_docs[0].embedding else None

        if not query_embedding:
            logger.error("Failed to generate query embedding for hybrid search")
            return []

        search_results = self.vector_store.search(
            query_embedding=query_embedding,
            n_results=n_results,
            where=metadata_filter
        )

        results = []
        for rank, result in enumerate(search_results):
            score = result.score if result.score else 1.0 - (result.distance / 2.0)
            results.append((
                result.document.id,
                result.document,
                score,
                rank + 1
            ))

        return results

    async def _execute_graph_search(
        self,
        query: str,
        n_results: int
    ) -> List[Tuple[str, Document, float, int]]:
        """Execute graph search and return ranked results."""
        if not self.graph_store:
            return []

        # Generate query embedding for selecting relevant chunks from graph-identified papers
        query_embedding = None
        try:
            query_doc = Document(id="query", content=query, metadata={})
            embedded_docs = await self.embedder.embed_documents([query_doc])
            query_embedding = embedded_docs[0].embedding
            logger.debug("Generated query embedding for graph chunk selection")
        except Exception as e:
            logger.debug(f"Could not generate query embedding: {e}")

        results = []
        seen_ids: Set[str] = set()

        # Extract ArXiv IDs from query
        arxiv_ids = re.findall(r'\d{4}\.\d{4,5}', query)

        # Extract paper titles from query (quoted text or capitalized phrases)
        # Look for patterns like: "Paper Title" or Paper Title (when following certain keywords)
        quoted_titles = re.findall(r'"([^"]+)"', query)
        quoted_titles.extend(re.findall(r"'([^']+)'", query))

        # Look for paper mentions after keywords like "paper", "survey", "work"
        paper_keywords = r'(?:paper|survey|work|article)\s+["\']?([A-Z][^"\'.,;:!?\n]+?)["\']?\s+(?:paper|by|influence|cite)'
        potential_titles = re.findall(paper_keywords, query)
        quoted_titles.extend(potential_titles)

        # Search for papers by title
        paper_identifiers = []
        for title in quoted_titles:
            title_clean = title.strip()
            if len(title_clean) > 10:  # Reasonable title length
                # Search for papers with similar titles in the graph
                try:
                    matching_papers = self.graph_store.get_papers_by_title_substring(title_clean)
                    for paper in matching_papers[:2]:  # Top 2 matches per title
                        paper_id = paper.get("arxiv_id") or paper.get("_key")
                        if paper_id:
                            paper_identifiers.append(paper_id)
                            logger.debug(f"Found paper by title: {title_clean} -> {paper_id}")
                except Exception as e:
                    logger.debug(f"Error searching by title '{title_clean}': {e}")

        # Combine ArXiv IDs and title-based identifiers
        all_paper_ids = list(set(arxiv_ids + paper_identifiers))

        # If we found specific papers mentioned in query, use citation relationships
        if all_paper_ids:
            logger.info(f"Found {len(all_paper_ids)} papers mentioned in query: {all_paper_ids}")

            # For queries about influence/relationships between papers
            if len(all_paper_ids) >= 2:
                # Query mentions multiple papers - likely asking about relationships
                paper_a, paper_b = all_paper_ids[0], all_paper_ids[1]
                logger.debug(f"Analyzing relationship between {paper_a} and {paper_b}")

                # Get both papers and their citation relationship
                for paper_id in [paper_a, paper_b]:
                    try:
                        paper_doc = self.graph_store.get_paper_by_id(paper_id)
                        if paper_doc:
                            doc = await self._get_document_from_graph(paper_doc, query_embedding)
                            if doc and doc.id not in seen_ids:
                                results.append((doc.id, doc, 1.0, len(results) + 1))
                                seen_ids.add(doc.id)
                    except Exception as e:
                        logger.debug(f"Error fetching paper {paper_id}: {e}")

                # Get citations between them
                try:
                    citations = self.graph_store.get_citations_for_paper(paper_a, direction="outbound")
                    for rank, cited_paper in enumerate(citations):
                        cited_id = cited_paper.get("arxiv_id") or cited_paper.get("_key")
                        if cited_id == paper_b or cited_paper.get("_key") not in seen_ids:
                            doc = await self._get_document_from_graph(cited_paper, query_embedding)
                            if doc and doc.id not in seen_ids:
                                score = 0.9 - (rank * 0.1)
                                results.append((doc.id, doc, score, len(results) + 1))
                                seen_ids.add(doc.id)
                except Exception as e:
                    logger.debug(f"Error getting citations for {paper_a}: {e}")

            # For single paper queries, get related papers via citations
            elif len(all_paper_ids) == 1:
                paper_id = all_paper_ids[0]
                logger.debug(f"Getting citations and related papers for {paper_id}")

                # Get the paper itself
                try:
                    paper_doc = self.graph_store.get_paper_by_id(paper_id)
                    if paper_doc:
                        doc = await self._get_document_from_graph(paper_doc, query_embedding)
                        if doc and doc.id not in seen_ids:
                            results.append((doc.id, doc, 1.0, len(results) + 1))
                            seen_ids.add(doc.id)
                except Exception as e:
                    logger.debug(f"Error fetching paper {paper_id}: {e}")

                # Get papers it cites
                try:
                    citations = self.graph_store.get_citations_for_paper(paper_id, direction="outbound", limit=n_results // 2)
                    for rank, cited_paper in enumerate(citations):
                        if cited_paper.get("_key") not in seen_ids:
                            doc = await self._get_document_from_graph(cited_paper, query_embedding)
                            if doc and doc.id not in seen_ids:
                                score = 0.8 - (rank * 0.05)
                                results.append((doc.id, doc, score, len(results) + 1))
                                seen_ids.add(doc.id)
                except Exception as e:
                    logger.debug(f"Error getting citations for {paper_id}: {e}")

                # Get papers citing it
                try:
                    citing_papers = self.graph_store.get_citations_for_paper(paper_id, direction="inbound", limit=n_results // 2)
                    for rank, citing_paper in enumerate(citing_papers):
                        if citing_paper.get("_key") not in seen_ids:
                            doc = await self._get_document_from_graph(citing_paper, query_embedding)
                            if doc and doc.id not in seen_ids:
                                score = 0.7 - (rank * 0.05)
                                results.append((doc.id, doc, score, len(results) + 1))
                                seen_ids.add(doc.id)
                except Exception as e:
                    logger.debug(f"Error getting citing papers for {paper_id}: {e}")

        # Fallback: concept-based search if no specific papers identified
        if not results:
            logger.debug("No specific papers found, falling back to concept search")
            query_words = re.findall(r'\b[a-z]{4,}\b', query.lower())

            for concept in query_words[:3]:  # Limit to first 3 significant words
                try:
                    concept_papers = self.graph_store.get_papers_by_concept(concept, limit=n_results // 3)
                    for rank, paper in enumerate(concept_papers):
                        paper_id = paper.get("_key")
                        if paper_id and paper_id not in seen_ids:
                            doc = await self._get_document_from_graph(paper, query_embedding)
                            if doc:
                                score = 0.6 - (rank / max(len(concept_papers), 1)) * 0.2
                                results.append((paper_id, doc, score, rank + 1))
                                seen_ids.add(paper_id)
                except Exception as e:
                    logger.debug(f"Error searching by concept '{concept}': {e}")

        # Sort by score
        results.sort(key=lambda x: x[2], reverse=True)

        logger.info(f"Graph search found {len(results)} results")
        return results[:n_results]

    def _calculate_reference_density(self, text: str) -> float:
        """Calculate reference/citation density in text."""
        import re

        citation_markers = len(re.findall(r'\[\d+\]', text))
        et_al_count = text.count('et al.')
        arxiv_count = text.lower().count('arxiv')
        year_patterns = len(re.findall(r'\(\d{4}\)', text))

        text_len = len(text)
        density = (citation_markers * 10 + et_al_count * 5 +
                  year_patterns * 3 + arxiv_count * 5) / max(text_len, 1)

        return density

    def _has_substantive_content(self, text: str) -> bool:
        """Check if chunk contains substantive narrative text."""
        import re

        # Count sentences (rough heuristic: ends with . ! ?)
        sentences = re.split(r'[.!?]+', text)
        sentence_count = len([s for s in sentences if len(s.strip()) > 20])

        # Should have at least 3 substantial sentences
        if sentence_count < 3:
            return False

        # Check for narrative indicators (verbs, articles)
        narrative_words = ['the', 'we', 'our', 'propose', 'show', 'demonstrate',
                          'use', 'apply', 'evaluate', 'experiment', 'results']
        narrative_count = sum(text.lower().count(word) for word in narrative_words)

        # Should have reasonable narrative density
        narrative_density = narrative_count / max(len(text.split()), 1)
        return narrative_density > 0.02  # At least 2% narrative words

    async def _filter_low_quality_chunks(
        self,
        results: List[Tuple[str, Document, float, int]]
    ) -> List[Tuple[str, Document, float, int]]:
        """
        Filter out low-quality chunks (bibliography, tables, acknowledgments).

        Checks:
        1. Metadata flag (if available from chunking)
        2. Reference density (bibliography detection)
        3. Narrative text presence (substantive content)
        """
        filtered = []

        for doc_id, doc, score, rank in results:
            # Check 1: Metadata flag (if exists from chunking)
            if doc.metadata.get('is_bibliography', False):
                logger.debug(f"Filtered bibliography chunk by metadata: {doc_id}")
                continue

            # Check 2: Calculate reference density on-the-fly (for non-reprocessed chunks)
            ref_density = self._calculate_reference_density(doc.content)
            if ref_density > 0.08:  # Matches chunking threshold
                logger.debug(f"Filtered high reference density chunk ({ref_density:.3f}): {doc_id}")
                continue

            # Check 3: Check for substantive narrative text
            if not self._has_substantive_content(doc.content):
                logger.debug(f"Filtered non-substantive chunk: {doc_id}")
                continue

            filtered.append((doc_id, doc, score, rank))

        return filtered

    async def _fuse_with_rrf(
        self,
        vector_results: List[Tuple[str, Document, float, int]],
        graph_results: List[Tuple[str, Document, float, int]]
    ) -> List[HybridSearchResult]:
        """Fuse results using Reciprocal Rank Fusion with quality filtering."""
        # Filter low-quality chunks before fusion
        quality_vector = await self._filter_low_quality_chunks(vector_results)
        quality_graph = await self._filter_low_quality_chunks(graph_results)

        logger.debug(f"Quality filter: vector {len(vector_results)} → {len(quality_vector)}, "
                    f"graph {len(graph_results)} → {len(quality_graph)}")

        # Prepare rankings for RRF (using filtered results)
        vector_ranking = [(doc_id, (doc, score, rank)) for doc_id, doc, score, rank in quality_vector]
        graph_ranking = [(doc_id, (doc, score, rank)) for doc_id, doc, score, rank in quality_graph]

        # Apply RRF
        fused = self.fusion.reciprocal_rank_fusion([vector_ranking, graph_ranking])

        # Build results (using filtered results)
        doc_map = {doc_id: doc for doc_id, doc, _, _ in quality_vector + quality_graph}
        vector_ranks = {doc_id: rank for doc_id, _, _, rank in quality_vector}
        graph_ranks = {doc_id: rank for doc_id, _, _, rank in quality_graph}

        results = []
        for doc_id, rrf_score in fused:
            if doc_id in doc_map:
                source = "both" if (doc_id in vector_ranks and doc_id in graph_ranks) else \
                        "vector" if doc_id in vector_ranks else "graph"

                results.append(HybridSearchResult(
                    document=doc_map[doc_id],
                    score=rrf_score,
                    source=source,
                    vector_rank=vector_ranks.get(doc_id),
                    graph_rank=graph_ranks.get(doc_id),
                    metadata={"fusion_method": "rrf"}
                ))

        return results

    async def _fuse_with_weights(
        self,
        vector_results: List[Tuple[str, Document, float, int]],
        graph_results: List[Tuple[str, Document, float, int]],
        vector_weight: float,
        graph_weight: float
    ) -> List[HybridSearchResult]:
        """Fuse results using weighted score combination with quality filtering."""
        # Filter low-quality chunks before fusion
        quality_vector = await self._filter_low_quality_chunks(vector_results)
        quality_graph = await self._filter_low_quality_chunks(graph_results)

        logger.debug(f"Quality filter: vector {len(vector_results)} → {len(quality_vector)}, "
                    f"graph {len(graph_results)} → {len(quality_graph)}")

        # Prepare scores for weighted fusion (using filtered results)
        vector_scores = [(doc_id, score) for doc_id, doc, score, rank in quality_vector]
        graph_scores = [(doc_id, score) for doc_id, doc, score, rank in quality_graph]

        # Apply weighted fusion
        fused = self.fusion.weighted_fusion(
            vector_scores, graph_scores, vector_weight, graph_weight
        )

        # Build results (using filtered results)
        doc_map = {doc_id: doc for doc_id, doc, _, _ in quality_vector + quality_graph}
        vector_ranks = {doc_id: rank for doc_id, _, _, rank in quality_vector}
        graph_ranks = {doc_id: rank for doc_id, _, _, rank in quality_graph}

        results = []
        for doc_id, weighted_score in fused:
            if doc_id in doc_map:
                source = "both" if (doc_id in vector_ranks and doc_id in graph_ranks) else \
                        "vector" if doc_id in vector_ranks else "graph"

                results.append(HybridSearchResult(
                    document=doc_map[doc_id],
                    score=weighted_score,
                    source=source,
                    vector_rank=vector_ranks.get(doc_id),
                    graph_rank=graph_ranks.get(doc_id),
                    metadata={"fusion_method": "weighted", "weights": f"v={vector_weight},g={graph_weight}"}
                ))

        return results

    async def _get_document_from_graph(
        self,
        paper: Dict[str, Any],
        query_embedding: Optional[List[float]] = None
    ) -> Optional[Document]:
        """
        Convert graph paper document to Document object.

        Retrieves the most relevant chunk from the paper based on query embedding.
        Falls back to creating from graph data if no chunks found.

        Args:
            paper: Paper metadata from graph
            query_embedding: Query embedding for finding most relevant chunk
        """
        paper_id = paper.get("_key") or paper.get("arxiv_id")

        # Try to get most relevant chunk from vector store using query embedding
        if query_embedding:
            try:
                # Search for chunks belonging to this paper, ranked by relevance
                results = self.vector_store.search(
                    query_embedding=query_embedding,
                    n_results=3,  # Get top 3 chunks to filter bibliography
                    where={"parent_document_id": paper_id}
                )

                # Return first non-bibliography chunk
                for result in results:
                    if not result.document.metadata.get("is_bibliography", False):
                        logger.debug(f"Retrieved relevant chunk for paper {paper_id} (rank in paper)")
                        return result.document

                # If all chunks are bibliography, return first one anyway
                if results:
                    logger.debug(f"Only bibliography chunks found for {paper_id}, using first result")
                    return results[0].document

            except Exception as e:
                logger.debug(f"Could not search chunks for paper {paper_id}: {e}")

        # Fallback: try exact ID match (for non-chunked papers)
        try:
            doc = self.vector_store.get(paper_id)
            if doc:
                logger.debug(f"Retrieved paper by exact ID: {paper_id}")
                return doc
        except Exception as e:
            logger.debug(f"Could not fetch document {paper_id} by ID: {e}")

        # Final fallback: create document from graph data
        logger.debug(f"Creating document from graph data for {paper_id}")
        return Document(
            id=paper_id,
            content=paper.get("abstract", "") or paper.get("content", ""),
            metadata={
                "arxiv_id": paper.get("arxiv_id"),
                "title": paper.get("title"),
                "authors": paper.get("authors", []),
                "categories": paper.get("categories", []),
                "published_date": paper.get("published_date"),
                "source": "graph"
            }
        )