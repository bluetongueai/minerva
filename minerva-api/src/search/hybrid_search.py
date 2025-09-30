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
        "builds on", "based on", "extends"
    }

    # Keywords indicating conceptual queries
    CONCEPTUAL_KEYWORDS = {
        "about", "topic", "concept", "field", "area",
        "papers on", "research in", "work on",
        "studies about", "focuses on"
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

        # Classification logic
        if has_arxiv_id or (has_relational and (has_author_mention or "paper" in query_lower)):
            return QueryType.RELATIONAL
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
        default_n_results: int = 10,
        fusion_method: str = "rrf",  # "rrf" or "weighted"
        overview_boost: float = 2.5  # Boost factor for PaperOverview documents
    ):
        """
        Initialize hybrid search service.

        Args:
            vector_store: ChromaDB vector store
            embedder: Document embedder for query embedding
            graph_store: ArangoDB graph store (optional)
            default_n_results: Default number of results to return
            fusion_method: Result fusion method ("rrf" or "weighted")
            overview_boost: Score multiplier for PaperOverview documents (default 2.5x)
        """
        self.vector_store = vector_store
        self.embedder = embedder
        self.graph_store = graph_store
        self.default_n_results = default_n_results
        self.fusion_method = fusion_method
        self.overview_boost = overview_boost
        self.classifier = QueryClassifier()
        self.fusion = ResultFusion()

        logger.info(
            f"Initialized HybridSearchService with fusion_method={fusion_method}, "
            f"graph_enabled={graph_store is not None}, overview_boost={overview_boost}x"
        )

    async def search(
        self,
        query: str,
        n_results: Optional[int] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
        query_type: Optional[QueryType] = None,
        vector_weight: float = 0.6,
        graph_weight: float = 0.4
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

        Returns:
            List of HybridSearchResult objects ranked by relevance
        """
        n_results = n_results or self.default_n_results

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

            # Apply overview boost and re-sort
            results = self._apply_overview_boost(results)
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

        # Apply overview boost and re-sort
        results = self._apply_overview_boost(results)
        return results

    def _apply_overview_boost(self, results: List[HybridSearchResult]) -> List[HybridSearchResult]:
        """
        Apply score boost to PaperOverview documents and re-sort.

        PaperOverview documents contain rich LLM-generated analysis and should
        be prioritized in search results.

        Args:
            results: List of search results

        Returns:
            Boosted and re-sorted results
        """
        boosted_count = 0
        for result in results:
            doc_type = result.document.metadata.get("document_type")
            if doc_type == "overview":
                original_score = result.score
                result.score *= self.overview_boost
                result.metadata["boosted"] = True
                result.metadata["original_score"] = original_score
                boosted_count += 1
                logger.debug(
                    f"Boosted overview document {result.document.id}: "
                    f"{original_score:.4f} → {result.score:.4f} ({self.overview_boost}x)"
                )

        if boosted_count > 0:
            logger.info(f"Applied {self.overview_boost}x boost to {boosted_count} overview documents")
            # Re-sort after boosting
            results.sort(key=lambda x: x.score, reverse=True)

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
                        doc = await self._get_document_from_graph(paper)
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
                        doc = await self._get_document_from_graph(paper)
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

        # Try to extract concepts from query
        # Simple approach: use significant words as potential concepts
        query_words = re.findall(r'\b[a-z]{4,}\b', query.lower())

        results = []
        seen_ids: Set[str] = set()

        # Search by concepts
        for concept in query_words[:3]:  # Limit to first 3 significant words
            concept_papers = self.graph_store.get_papers_by_concept(concept, limit=n_results // 3)
            for rank, paper in enumerate(concept_papers):
                paper_id = paper.get("_key")
                if paper_id and paper_id not in seen_ids:
                    doc = await self._get_document_from_graph(paper)
                    if doc:
                        # Score based on inverse rank
                        score = 1.0 - (rank / max(len(concept_papers), 1))
                        results.append((paper_id, doc, score, rank + 1))
                        seen_ids.add(paper_id)

        # Sort by score
        results.sort(key=lambda x: x[2], reverse=True)

        return results[:n_results]

    async def _fuse_with_rrf(
        self,
        vector_results: List[Tuple[str, Document, float, int]],
        graph_results: List[Tuple[str, Document, float, int]]
    ) -> List[HybridSearchResult]:
        """Fuse results using Reciprocal Rank Fusion."""
        # Prepare rankings for RRF
        vector_ranking = [(doc_id, (doc, score, rank)) for doc_id, doc, score, rank in vector_results]
        graph_ranking = [(doc_id, (doc, score, rank)) for doc_id, doc, score, rank in graph_results]

        # Apply RRF
        fused = self.fusion.reciprocal_rank_fusion([vector_ranking, graph_ranking])

        # Build results
        doc_map = {doc_id: doc for doc_id, doc, _, _ in vector_results + graph_results}
        vector_ranks = {doc_id: rank for doc_id, _, _, rank in vector_results}
        graph_ranks = {doc_id: rank for doc_id, _, _, rank in graph_results}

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
        """Fuse results using weighted score combination."""
        # Prepare scores for weighted fusion
        vector_scores = [(doc_id, score) for doc_id, doc, score, rank in vector_results]
        graph_scores = [(doc_id, score) for doc_id, doc, score, rank in graph_results]

        # Apply weighted fusion
        fused = self.fusion.weighted_fusion(
            vector_scores, graph_scores, vector_weight, graph_weight
        )

        # Build results
        doc_map = {doc_id: doc for doc_id, doc, _, _ in vector_results + graph_results}
        vector_ranks = {doc_id: rank for doc_id, _, _, rank in vector_results}
        graph_ranks = {doc_id: rank for doc_id, _, _, rank in graph_results}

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

    async def _get_document_from_graph(self, paper: Dict[str, Any]) -> Optional[Document]:
        """
        Convert graph paper document to Document object.

        Attempts to fetch full document from vector store first,
        falls back to creating from graph data.
        """
        paper_id = paper.get("_key")

        # Try to get from vector store for full content
        try:
            doc = self.vector_store.get(paper_id)
            if doc:
                return doc
        except Exception as e:
            logger.debug(f"Could not fetch document {paper_id} from vector store: {e}")

        # Fallback: create document from graph data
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