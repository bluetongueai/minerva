"""Tool for finding related papers through graph traversal."""

from typing import Dict, Any, Optional, List
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class GetRelatedPapersTool(Tool):
    """
    Find papers related through the knowledge graph.

    This tool uses graph traversal to find papers related through:
    - Co-citation (papers cited together by similar papers)
    - Bibliographic coupling (papers citing similar works)
    - Shared concepts (papers referencing similar technical concepts)
    - Multi-hop citation relationships

    Results are ranked by relevance based on the number of shared connections.
    """

    def __init__(self, graph_store: Optional[ArangoDBGraphStore] = None):
        """
        Initialize the related papers tool.

        Args:
            graph_store: ArangoDB graph store instance
        """
        super().__init__(
            name="get_related_papers",
            description=(
                "Find papers related to a given paper through knowledge graph analysis. "
                "Uses graph traversal to discover papers with similar citation patterns "
                "(co-citation and bibliographic coupling) and shared technical concepts. "
                "Results are ranked by relevance. Use this to discover papers on similar "
                "topics or complementary research."
            )
        )
        self.graph_store = graph_store

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Build parameter definitions."""
        return {
            "paper_id": ToolParameter(
                name="paper_id",
                type=ToolParameterType.STRING,
                description="Unique identifier of the source paper",
                required=True,
                min_length=1
            ),
            "max_depth": ToolParameter(
                name="max_depth",
                type=ToolParameterType.INTEGER,
                description="Maximum traversal depth in the citation graph (1-5 hops)",
                required=False,
                default=2,
                min_value=1,
                max_value=5
            ),
            "limit": ToolParameter(
                name="limit",
                type=ToolParameterType.INTEGER,
                description="Maximum number of related papers to return",
                required=False,
                default=10,
                min_value=1,
                max_value=50
            ),
            "min_relevance": ToolParameter(
                name="min_relevance",
                type=ToolParameterType.INTEGER,
                description="Minimum relevance score (shared connections) for results",
                required=False,
                default=1,
                min_value=1
            ),
            "include_concepts": ToolParameter(
                name="include_concepts",
                type=ToolParameterType.BOOLEAN,
                description="Include papers sharing technical concepts (default: True)",
                required=False,
                default=True
            ),
            "include_datasets": ToolParameter(
                name="include_datasets",
                type=ToolParameterType.BOOLEAN,
                description="Include papers using same datasets (default: True)",
                required=False,
                default=True
            ),
            "include_build_upon": ToolParameter(
                name="include_build_upon",
                type=ToolParameterType.BOOLEAN,
                description="Include papers building upon or built upon by this paper (default: True)",
                required=False,
                default=True
            ),
            "include_contradicts": ToolParameter(
                name="include_contradicts",
                type=ToolParameterType.BOOLEAN,
                description="Include papers that contradict or are contradicted by this paper (default: False)",
                required=False,
                default=False
            )
        }

    async def execute(
        self,
        paper_id: str,
        max_depth: int = 2,
        limit: int = 10,
        min_relevance: int = 1,
        include_concepts: bool = True,
        include_datasets: bool = True,
        include_build_upon: bool = True,
        include_contradicts: bool = False,
        **kwargs
    ) -> ToolResult:
        """
        Execute the tool to find related papers.

        Args:
            paper_id: Source paper identifier
            max_depth: Maximum graph traversal depth
            limit: Maximum number of results
            min_relevance: Minimum relevance score threshold
            include_concepts: Include papers sharing technical concepts
            include_datasets: Include papers using same datasets
            include_build_upon: Include papers with build-upon relationships
            include_contradicts: Include papers with contradiction relationships

        Returns:
            ToolResult with related papers ranked by relevance
        """
        if not self.graph_store:
            return ToolResult(
                success=False,
                error="Graph store is not available. Knowledge graph features are disabled."
            )

        try:
            logger.info(f"Finding related papers for: {paper_id} (depth={max_depth}, limit={limit})")

            # Strip _summary suffix if present (ChromaDB uses _summary, ArangoDB doesn't)
            graph_paper_id = paper_id.replace("_summary", "")

            # Dictionary to aggregate papers by ID with their relevance scores
            paper_scores = {}

            # 1. Get citation-based related papers
            citation_results = self.graph_store.get_related_papers(
                paper_id=graph_paper_id,
                max_depth=max_depth,
                limit=limit * 2  # Get more to allow for merging
            )

            for result in citation_results:
                paper = result.get("paper", {})
                paper_key = paper.get("_key")
                if paper_key and paper_key != paper_id:
                    if paper_key not in paper_scores:
                        paper_scores[paper_key] = {
                            "paper": paper,
                            "citation_score": result.get("relevance", 0),
                            "concept_score": 0,
                            "dataset_score": 0,
                            "relationship_types": ["citation"]
                        }
                    else:
                        paper_scores[paper_key]["citation_score"] = result.get("relevance", 0)

            logger.debug(f"Found {len(paper_scores)} papers from citation analysis")

            # 2. Get concept-based related papers if enabled
            if include_concepts:
                concept_results = self._get_papers_by_shared_concepts(graph_paper_id, limit * 2)

                for result in concept_results:
                    paper = result.get("paper", {})
                    paper_key = paper.get("_key")
                    concept_score = result.get("shared_concepts", 0)

                    if paper_key and paper_key != paper_id:
                        if paper_key not in paper_scores:
                            paper_scores[paper_key] = {
                                "paper": paper,
                                "citation_score": 0,
                                "concept_score": concept_score,
                                "dataset_score": 0,
                                "relationship_types": ["concept"]
                            }
                        else:
                            paper_scores[paper_key]["concept_score"] = concept_score
                            if "concept" not in paper_scores[paper_key]["relationship_types"]:
                                paper_scores[paper_key]["relationship_types"].append("concept")

                logger.debug(f"Found {len(concept_results)} papers from concept analysis")

            # 3. Get dataset-based related papers if enabled
            if include_datasets:
                dataset_results = self._get_papers_by_shared_datasets(graph_paper_id, limit * 2)

                for result in dataset_results:
                    paper = result.get("paper", {})
                    paper_key = paper.get("_key")
                    dataset_score = result.get("shared_datasets", 0)

                    if paper_key and paper_key != paper_id:
                        if paper_key not in paper_scores:
                            paper_scores[paper_key] = {
                                "paper": paper,
                                "citation_score": 0,
                                "concept_score": 0,
                                "dataset_score": dataset_score,
                                "relationship_types": ["dataset"]
                            }
                        else:
                            paper_scores[paper_key]["dataset_score"] = dataset_score
                            if "dataset" not in paper_scores[paper_key]["relationship_types"]:
                                paper_scores[paper_key]["relationship_types"].append("dataset")

                logger.debug(f"Found {len(dataset_results)} papers from dataset analysis")

            # 4. Get build-upon relationships if enabled
            if include_build_upon:
                build_upon_results = self.graph_store.get_papers_building_upon(graph_paper_id, direction="both", limit=limit)

                for result in build_upon_results:
                    paper = result.get("paper", {})
                    paper_key = paper.get("_key")
                    direction = result.get("direction", "build_upon")

                    if paper_key and paper_key != paper_id:
                        # Give higher score for direct build-upon relationships
                        if paper_key not in paper_scores:
                            paper_scores[paper_key] = {
                                "paper": paper,
                                "citation_score": 0,
                                "concept_score": 0,
                                "dataset_score": 0,
                                "relationship_types": [direction]
                            }
                        else:
                            if direction not in paper_scores[paper_key]["relationship_types"]:
                                paper_scores[paper_key]["relationship_types"].append(direction)
                        # Build-upon relationships get a fixed relevance boost
                        paper_scores[paper_key]["citation_score"] += 3

                logger.debug(f"Found {len(build_upon_results)} papers from build-upon analysis")

            # 5. Get contradiction relationships if enabled
            if include_contradicts:
                contradict_results = self.graph_store.get_papers_contradicting(graph_paper_id, limit=limit)

                for result in contradict_results:
                    paper = result.get("paper", {})
                    paper_key = paper.get("_key")
                    direction = result.get("direction", "contradicts")

                    if paper_key and paper_key != paper_id:
                        if paper_key not in paper_scores:
                            paper_scores[paper_key] = {
                                "paper": paper,
                                "citation_score": 0,
                                "concept_score": 0,
                                "dataset_score": 0,
                                "relationship_types": [direction]
                            }
                        else:
                            if direction not in paper_scores[paper_key]["relationship_types"]:
                                paper_scores[paper_key]["relationship_types"].append(direction)
                        # Contradiction relationships get a fixed relevance boost
                        paper_scores[paper_key]["citation_score"] += 2

                logger.debug(f"Found {len(contradict_results)} papers from contradiction analysis")

            if not paper_scores:
                return ToolResult(
                    success=True,
                    data={
                        "paper_id": paper_id,
                        "count": 0,
                        "related_papers": [],
                        "message": "No related papers found"
                    },
                    metadata={
                        "max_depth": max_depth,
                        "limit": limit,
                        "include_concepts": include_concepts
                    }
                )

            # Calculate combined relevance and format results
            formatted_papers = []
            for paper_key, data in paper_scores.items():
                # Combined relevance is sum of all scores
                combined_score = data["citation_score"] + data["concept_score"] + data["dataset_score"]

                # Skip if below relevance threshold
                if combined_score < min_relevance:
                    continue

                paper = data["paper"]
                formatted_papers.append({
                    "id": paper_key,
                    "arxiv_id": paper.get("arxiv_id"),
                    "title": paper.get("title"),
                    "authors": paper.get("authors", []),
                    "abstract": (paper.get("abstract", "")[:200] + "...") if paper.get("abstract") else None,
                    "published_date": paper.get("published_date"),
                    "categories": paper.get("categories", []),
                    "relevance_score": combined_score,
                    "citation_score": data["citation_score"],
                    "concept_score": data["concept_score"],
                    "dataset_score": data["dataset_score"],
                    "relationship_types": data["relationship_types"]
                })

            # Sort by combined relevance score
            formatted_papers.sort(key=lambda x: x["relevance_score"], reverse=True)

            # Limit to requested number
            formatted_papers = formatted_papers[:limit]

            logger.info(f"Found {len(formatted_papers)} related papers (after relevance filter and limit)")

            return ToolResult(
                success=True,
                data={
                    "paper_id": paper_id,
                    "count": len(formatted_papers),
                    "related_papers": formatted_papers,
                    "search_parameters": {
                        "max_depth": max_depth,
                        "limit": limit,
                        "min_relevance": min_relevance,
                        "include_concepts": include_concepts
                    }
                },
                metadata={
                    "max_depth": max_depth,
                    "total_found": len(formatted_papers),
                    "include_concepts": include_concepts
                }
            )

        except Exception as e:
            logger.error(f"Error finding related papers: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Failed to find related papers: {str(e)}"
            )

    def _get_papers_by_shared_concepts(
        self,
        paper_id: str,
        limit: int
    ) -> List[Dict[str, Any]]:
        """
        Find papers that share concepts with the given paper.

        Args:
            paper_id: Source paper ID
            limit: Maximum number of results

        Returns:
            List of papers with shared concept counts
        """
        if not self.graph_store or not self.graph_store.db:
            return []

        try:
            # AQL query to find papers sharing concepts with the source paper
            aql = """
            LET source_concepts = (
                FOR v IN 1..1 OUTBOUND @start_vertex @@concept_edge
                    RETURN v._key
            )

            FOR concept_key IN source_concepts
                FOR paper IN 1..1 INBOUND CONCAT(@concepts_collection, '/', concept_key) @@concept_edge
                    FILTER paper._key != @paper_id
                    COLLECT paper_doc = paper WITH COUNT INTO shared_count
                    SORT shared_count DESC
                    LIMIT @limit
                    RETURN {
                        paper: paper_doc,
                        shared_concepts: shared_count
                    }
            """

            bind_vars = {
                "start_vertex": f"{self.graph_store.config.papers_collection}/{paper_id}",
                "paper_id": paper_id,
                "@concept_edge": self.graph_store.config.references_concept_collection,
                "concepts_collection": self.graph_store.config.concepts_collection,
                "limit": limit
            }

            cursor = self.graph_store.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            logger.debug(f"Found {len(results)} papers sharing concepts with {paper_id}")
            return results

        except Exception as e:
            logger.error(f"Failed to get papers by shared concepts: {e}", exc_info=True)
            return []

    def _get_papers_by_shared_datasets(
        self,
        paper_id: str,
        limit: int
    ) -> List[Dict[str, Any]]:
        """
        Find papers that share datasets with the given paper.

        Args:
            paper_id: Source paper ID
            limit: Maximum number of results

        Returns:
            List of papers with shared dataset counts
        """
        if not self.graph_store or not self.graph_store.db:
            return []

        try:
            # AQL query to find papers sharing datasets with the source paper
            aql = """
            LET source_datasets = (
                FOR v IN 1..1 OUTBOUND @start_vertex @@dataset_edge
                    RETURN v._key
            )

            FOR dataset_key IN source_datasets
                FOR paper IN 1..1 INBOUND CONCAT(@datasets_collection, '/', dataset_key) @@dataset_edge
                    FILTER paper._key != @paper_id
                    COLLECT paper_doc = paper WITH COUNT INTO shared_count
                    SORT shared_count DESC
                    LIMIT @limit
                    RETURN {
                        paper: paper_doc,
                        shared_datasets: shared_count
                    }
            """

            bind_vars = {
                "start_vertex": f"{self.graph_store.config.papers_collection}/{paper_id}",
                "paper_id": paper_id,
                "@dataset_edge": self.graph_store.config.uses_dataset_collection,
                "datasets_collection": self.graph_store.config.datasets_collection,
                "limit": limit
            }

            cursor = self.graph_store.db.aql.execute(aql, bind_vars=bind_vars)
            results = list(cursor)

            logger.debug(f"Found {len(results)} papers sharing datasets with {paper_id}")
            return results

        except Exception as e:
            logger.error(f"Failed to get papers by shared datasets: {e}", exc_info=True)
            return []