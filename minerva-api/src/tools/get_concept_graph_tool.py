"""Tool for retrieving concept relationship graphs."""

from typing import Dict, Any, Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class GetConceptGraphTool(Tool):
    """
    Retrieve the concept graph for a paper, showing relationships between concepts.

    This tool visualizes the knowledge structure of a paper by showing:
    - Direct concepts referenced by the paper
    - Relationships between those concepts (related, part_of, similar, opposite)
    - Extended concept networks (up to specified depth)

    Useful for:
    - Understanding the conceptual structure of research
    - Finding relationships between technical ideas
    - Discovering concept hierarchies and taxonomies
    - Exploring multi-hop concept connections
    """

    def __init__(self, graph_store: Optional[ArangoDBGraphStore] = None):
        """
        Initialize the concept graph tool.

        Args:
            graph_store: ArangoDB graph store instance
        """
        super().__init__(
            name="get_concept_graph",
            description=(
                "Retrieve the concept relationship graph for a paper. "
                "Shows concepts referenced by the paper and relationships between those concepts "
                "(related, part_of, similar, opposite). Use this to understand the knowledge structure "
                "of a paper and discover how different technical ideas are connected."
            )
        )
        self.graph_store = graph_store

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Build parameter definitions."""
        return {
            "paper_id": ToolParameter(
                name="paper_id",
                type=ToolParameterType.STRING,
                description="Unique identifier of the paper",
                required=True,
                min_length=1
            ),
            "max_depth": ToolParameter(
                name="max_depth",
                type=ToolParameterType.INTEGER,
                description="Maximum depth for concept relationship traversal (1-3 hops)",
                required=False,
                default=2,
                min_value=1,
                max_value=3
            ),
            "include_descriptions": ToolParameter(
                name="include_descriptions",
                type=ToolParameterType.BOOLEAN,
                description="Include concept descriptions in results",
                required=False,
                default=True
            )
        }

    async def execute(
        self,
        paper_id: str,
        max_depth: int = 2,
        include_descriptions: bool = True,
        **kwargs
    ) -> ToolResult:
        """
        Execute the tool to retrieve concept graph.

        Args:
            paper_id: Paper identifier
            max_depth: Maximum depth for concept relationship traversal
            include_descriptions: Include concept descriptions in results

        Returns:
            ToolResult with concept graph structure
        """
        if not self.graph_store:
            return ToolResult(
                success=False,
                error="Graph store is not available. Knowledge graph features are disabled."
            )

        try:
            logger.info(f"Retrieving concept graph for paper: {paper_id} (max_depth={max_depth})")

            # Strip _summary suffix if present (ChromaDB uses _summary, ArangoDB doesn't)
            graph_paper_id = paper_id.replace("_summary", "")

            # Get concept graph from ArangoDB
            graph_data = self.graph_store.get_concept_graph(graph_paper_id, max_depth=max_depth)

            if "error" in graph_data:
                return ToolResult(
                    success=False,
                    error=f"Failed to retrieve concept graph: {graph_data['error']}"
                )

            direct_concepts = graph_data.get("direct_concepts", [])
            relationships = graph_data.get("relationships", [])

            if not direct_concepts:
                return ToolResult(
                    success=True,
                    data={
                        "paper_id": paper_id,
                        "concept_count": 0,
                        "relationship_count": 0,
                        "direct_concepts": [],
                        "relationships": [],
                        "message": "No concepts found for this paper"
                    },
                    metadata={"max_depth": max_depth}
                )

            # Format direct concepts
            formatted_concepts = []
            for concept in direct_concepts:
                concept_data = {
                    "key": concept.get("key"),
                    "label": concept.get("label"),
                    "type": concept.get("type")
                }
                if include_descriptions:
                    concept_data["description"] = concept.get("description")
                formatted_concepts.append(concept_data)

            # Format relationships
            formatted_relationships = []
            seen_relations = set()  # Deduplicate relationships

            for rel in relationships:
                from_key = rel.get("from")
                to_key = rel.get("to")
                rel_type = rel.get("relationship_type")
                relation_id = f"{from_key}->{to_key}:{rel_type}"

                if relation_id not in seen_relations:
                    seen_relations.add(relation_id)
                    related_concept = rel.get("related_concept", {})

                    rel_data = {
                        "from": from_key,
                        "to": to_key,
                        "relationship_type": rel_type,
                        "related_concept": {
                            "key": related_concept.get("key"),
                            "label": related_concept.get("label"),
                            "type": related_concept.get("type")
                        }
                    }

                    if include_descriptions:
                        rel_data["related_concept"]["description"] = related_concept.get("description")

                    formatted_relationships.append(rel_data)

            # Build summary statistics
            concept_types = {}
            for concept in formatted_concepts:
                concept_type = concept.get("type", "unknown")
                concept_types[concept_type] = concept_types.get(concept_type, 0) + 1

            relationship_types = {}
            for rel in formatted_relationships:
                rel_type = rel.get("relationship_type", "unknown")
                relationship_types[rel_type] = relationship_types.get(rel_type, 0) + 1

            logger.info(
                f"Retrieved concept graph: {len(formatted_concepts)} concepts, "
                f"{len(formatted_relationships)} relationships"
            )

            return ToolResult(
                success=True,
                data={
                    "paper_id": paper_id,
                    "concept_count": len(formatted_concepts),
                    "relationship_count": len(formatted_relationships),
                    "direct_concepts": formatted_concepts,
                    "relationships": formatted_relationships,
                    "summary": {
                        "concept_types": concept_types,
                        "relationship_types": relationship_types,
                        "max_depth": max_depth
                    }
                },
                metadata={
                    "max_depth": max_depth,
                    "concept_count": len(formatted_concepts),
                    "relationship_count": len(formatted_relationships)
                }
            )

        except Exception as e:
            logger.error(f"Error retrieving concept graph: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Failed to retrieve concept graph: {str(e)}"
            )
