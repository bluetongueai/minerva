"""Tool for finding papers by concept in the knowledge graph."""

from typing import Dict, Any, Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class GetConceptPapersTool(Tool):
    """
    Find papers that reference specific concepts in the knowledge graph.

    This tool queries the graph to find papers connected to concept nodes,
    enabling concept-based paper discovery. Useful for:
    - Finding papers about specific topics/methods
    - Exploring research areas
    - Discovering papers using particular techniques
    - Tracking concept adoption across papers
    """

    def __init__(self, graph_store: Optional[ArangoDBGraphStore] = None):
        """
        Initialize the concept papers tool.

        Args:
            graph_store: ArangoDB graph store instance
        """
        super().__init__(
            name="get_papers_by_concept",
            description=(
                "Find papers that reference a specific concept in the knowledge graph. "
                "Concepts are extracted technical terms, methods, or topics. "
                "Use this to discover papers about specific subjects or using particular techniques."
            )
        )
        self.graph_store = graph_store

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Build parameter definitions."""
        return {
            "concept": ToolParameter(
                name="concept",
                type=ToolParameterType.STRING,
                description=(
                    "Name of the concept to search for (e.g., 'transformer', 'reinforcement learning', "
                    "'knowledge graph'). Case-insensitive, spaces will be normalized."
                ),
                required=True,
                min_length=1
            ),
            "limit": ToolParameter(
                name="limit",
                type=ToolParameterType.INTEGER,
                description="Maximum number of papers to return",
                required=False,
                default=20,
                min_value=1,
                max_value=100
            ),
            "search_mode": ToolParameter(
                name="search_mode",
                type=ToolParameterType.STRING,
                description=(
                    "Search mode: 'exact' for exact concept match, 'fuzzy' to search for similar concepts first"
                ),
                required=False,
                default="exact",
                enum=["exact", "fuzzy"]
            ),
            "include_abstract": ToolParameter(
                name="include_abstract",
                type=ToolParameterType.BOOLEAN,
                description="Include paper abstracts in results",
                required=False,
                default=False
            )
        }

    async def execute(
        self,
        concept: str,
        limit: int = 20,
        search_mode: str = "exact",
        include_abstract: bool = False,
        **kwargs
    ) -> ToolResult:
        """
        Execute the tool to find papers by concept.

        Args:
            concept: Concept name to search for
            limit: Maximum number of results
            search_mode: 'exact' or 'fuzzy' search
            include_abstract: Include abstracts in results

        Returns:
            ToolResult with papers referencing the concept
        """
        if not self.graph_store:
            return ToolResult(
                success=False,
                error="Graph store is not available. Knowledge graph features are disabled."
            )

        try:
            logger.info(f"Finding papers by concept: {concept} (mode={search_mode})")

            papers = []

            if search_mode == "fuzzy":
                # Search for matching concepts first
                matching_concepts = self.graph_store.search_concepts(concept, limit=5)

                if not matching_concepts:
                    return ToolResult(
                        success=True,
                        data={
                            "concept": concept,
                            "search_mode": search_mode,
                            "count": 0,
                            "papers": [],
                            "matching_concepts": [],
                            "message": f"No concepts found matching '{concept}'"
                        },
                        metadata={"search_mode": search_mode}
                    )

                # Get papers for each matching concept
                all_papers = []
                used_concept_names = []

                for concept_node in matching_concepts:
                    concept_name = concept_node.get("name", "")
                    used_concept_names.append(concept_name)

                    concept_papers = self.graph_store.get_papers_by_concept(
                        concept_name=concept_name,
                        limit=limit
                    )
                    all_papers.extend(concept_papers)

                # Deduplicate papers by ID
                seen_ids = set()
                papers = []
                for paper in all_papers:
                    paper_id = paper.get("_key")
                    if paper_id and paper_id not in seen_ids:
                        papers.append(paper)
                        seen_ids.add(paper_id)
                        if len(papers) >= limit:
                            break

                logger.info(f"Fuzzy search found {len(papers)} papers across {len(matching_concepts)} concepts")

            else:  # exact mode
                papers = self.graph_store.get_papers_by_concept(
                    concept_name=concept,
                    limit=limit
                )
                used_concept_names = [concept] if papers else []

            if not papers:
                return ToolResult(
                    success=True,
                    data={
                        "concept": concept,
                        "search_mode": search_mode,
                        "count": 0,
                        "papers": [],
                        "message": f"No papers found referencing concept '{concept}'"
                    },
                    metadata={
                        "concept": concept,
                        "search_mode": search_mode
                    }
                )

            # Format results
            formatted_papers = []
            for paper in papers:
                paper_data = {
                    "id": paper.get("_key"),
                    "arxiv_id": paper.get("arxiv_id"),
                    "title": paper.get("title"),
                    "authors": paper.get("authors", []),
                    "published_date": paper.get("published_date"),
                    "categories": paper.get("categories", [])
                }

                if include_abstract:
                    abstract = paper.get("abstract", "")
                    paper_data["abstract"] = abstract if len(abstract) <= 300 else abstract[:300] + "..."

                formatted_papers.append(paper_data)

            result_data = {
                "concept": concept,
                "search_mode": search_mode,
                "count": len(formatted_papers),
                "papers": formatted_papers
            }

            if search_mode == "fuzzy":
                result_data["matching_concepts"] = used_concept_names

            logger.info(f"Found {len(formatted_papers)} papers for concept '{concept}'")

            return ToolResult(
                success=True,
                data=result_data,
                metadata={
                    "concept": concept,
                    "search_mode": search_mode,
                    "paper_count": len(formatted_papers)
                }
            )

        except Exception as e:
            logger.error(f"Error finding papers by concept: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Failed to find papers by concept: {str(e)}"
            )