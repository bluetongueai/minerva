"""Graph ingestion stage for storing papers and relationships in ArangoDB."""

from typing import List, Optional
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.documents.paper import Paper
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class GraphIngestStage(PipelineStage):
    """
    Stage that ingests papers into ArangoDB knowledge graph.

    This stage:
    1. Inserts paper nodes with full metadata
    2. Creates author nodes and authorship edges
    3. Creates citation edges from extracted references
    4. Creates concept nodes and concept reference edges (from entity extraction)
    5. Creates tool/organization nodes and relationships
    """

    def __init__(
        self,
        graph_store: ArangoDBGraphStore,
        name: Optional[str] = None
    ):
        """
        Initialize the graph ingestion stage.

        Args:
            graph_store: ArangoDB graph store instance
            name: Optional stage name
        """
        super().__init__(name or "GraphIngestStage")
        self.graph_store = graph_store

    async def process(
        self,
        documents: List[Paper],
        context: Optional[PipelineContext] = None
    ) -> List[Paper]:
        """
        Process papers and ingest them into the knowledge graph.

        Args:
            documents: List of Papers to ingest
            context: Optional pipeline context

        Returns:
            List of processed papers (unchanged, but now in graph)
        """
        logger.info(f"Ingesting {len(documents)} papers into knowledge graph")

        total_papers = 0
        total_authors = 0
        total_citations = 0
        total_concepts = 0
        total_orgs = 0
        total_tools = 0

        for paper in documents:
            logger.debug(f"Ingesting paper {paper.id} into graph")

            try:
                # Build citation network (inserts paper, authors, citations)
                # Now idempotent due to upsert operations in graph_store
                stats = self.graph_store.build_citation_network(paper)

                total_papers += stats.get("papers", 0)
                total_authors += stats.get("authors", 0)
                total_citations += stats.get("citations", 0)

                # Extract and insert concepts from metadata
                if paper.metadata:
                    concepts = paper.metadata.get("extracted_concepts", [])
                    for concept in concepts:
                        concept_key = self.graph_store.insert_concept(
                            concept_name=concept,
                            metadata={"extracted_from": paper.id}
                        )
                        # Create edge from paper to concept
                        self.graph_store.create_concept_edge(
                            paper_id=paper.id,
                            concept_key=concept_key,
                            metadata={"extraction_confidence": "high"}
                        )
                        total_concepts += 1

                    # Extract and insert organizations
                    organizations = paper.metadata.get("extracted_organizations", [])
                    for org in organizations:
                        org_key = self.graph_store.insert_concept(
                            concept_name=org,
                            metadata={
                                "type": "organization",
                                "extracted_from": paper.id
                            }
                        )
                        # Create edge from paper to organization
                        self.graph_store.create_concept_edge(
                            paper_id=paper.id,
                            concept_key=org_key,
                            metadata={"relationship": "affiliated_with"}
                        )
                        total_orgs += 1

                    # Extract and insert tools
                    tools = paper.metadata.get("extracted_tools", [])
                    for tool in tools:
                        tool_key = self.graph_store.insert_concept(
                            concept_name=tool,
                            metadata={
                                "type": "tool",
                                "extracted_from": paper.id
                            }
                        )
                        # Create edge from paper to tool
                        self.graph_store.create_concept_edge(
                            paper_id=paper.id,
                            concept_key=tool_key,
                            metadata={"relationship": "uses_tool"}
                        )
                        total_tools += 1

                logger.debug(
                    f"Successfully ingested paper {paper.id}: "
                    f"{stats.get('authors', 0)} authors, "
                    f"{stats.get('citations', 0)} citations, "
                    f"{len(concepts) if paper.metadata else 0} concepts"
                )

            except Exception as e:
                logger.error(f"Failed to ingest paper {paper.id} into graph: {e}")
                if context:
                    context.add_error(self.name, f"Failed to ingest {paper.id}: {str(e)}")
                # Continue processing other papers
                continue

        logger.info(
            f"Graph ingestion complete: "
            f"{total_papers} papers, "
            f"{total_authors} authors, "
            f"{total_citations} citations, "
            f"{total_concepts} concepts, "
            f"{total_orgs} organizations, "
            f"{total_tools} tools"
        )

        if context:
            context.set_stage_output(self.name, {
                "papers_ingested": total_papers,
                "authors_inserted": total_authors,
                "citations_created": total_citations,
                "concepts_inserted": total_concepts,
                "organizations_inserted": total_orgs,
                "tools_inserted": total_tools,
                "documents_processed": len(documents)
            })

        return documents

    async def cleanup(self) -> None:
        """Clean up resources."""
        logger.info("Closing ArangoDB graph store connection")
        self.graph_store.close()