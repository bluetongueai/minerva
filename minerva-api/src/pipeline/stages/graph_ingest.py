"""Graph ingestion stage for storing papers and relationships in ArangoDB."""

from typing import List, Optional
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.paper import Paper
from src.types.concept import Concept
from src.types.reference import Reference
from src.types.dataset import Dataset
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class GraphIngestStage(PipelineStage):
    """
    Stage that ingests papers and all extracted entities into ArangoDB knowledge graph.

    This stage ingests:
    1. Papers (with full metadata)
    2. Authors (with authorship edges)
    3. Concepts (with full Concept data: label, description, type, context, related_concepts)
    4. References (bibliographic citations as nodes)
    5. Datasets (with usage relationship edges)
    6. Source Code (with provides_code edges)
    7. Complex relationships:
       - Concept-to-concept relationships
       - Paper-to-paper relationships (builds_upon, contradicts)
       - Citation edges to both papers and references

    The stage reads extraction results from pipeline context (ConceptExtractionStage,
    ReferenceExtractionStage, DatasetExtractionStage output) and paper metadata
    (from EntityExtractionStage, CodeExtractionStage).
    """

    def __init__(
        self,
        graph_store: Optional[ArangoDBGraphStore] = None,
        name: Optional[str] = None
    ):
        """
        Initialize the graph ingestion stage.

        Args:
            graph_store: ArangoDB graph store instance (can also be provided via context)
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
        Process papers and ingest them into the knowledge graph with all extracted entities.

        Args:
            documents: List of Papers to ingest
            context: Optional pipeline context (contains extraction stage outputs)

        Returns:
            List of processed papers (unchanged, but now in graph)
        """
        # Get graph store from context if not provided in constructor
        if not self.graph_store and context:
            self.graph_store = context.metadata.get("graph_store")

        # Ensure we have a graph store - this is required
        if not self.graph_store:
            raise ValueError("GraphIngestStage requires a graph_store (via constructor or context)")

        logger.info(f"Ingesting {len(documents)} papers with extracted entities into knowledge graph")

        # Get extraction results from pipeline context
        concepts_output = context.get_stage_output("ConceptExtractionStage") if context else None
        references_output = context.get_stage_output("ReferenceExtractionStage") if context else None
        datasets_output = context.get_stage_output("DatasetExtractionStage") if context else None

        # Extract structured data
        all_concepts: List[Concept] = concepts_output.get("concepts", []) if concepts_output else []
        all_references: List[Reference] = references_output.get("references", []) if references_output else []
        all_datasets: List[Dataset] = datasets_output.get("datasets", []) if datasets_output else []

        # Tracking stats
        stats = {
            "papers": 0,
            "authors": 0,
            "citations": 0,
            "concepts": 0,
            "concept_relations": 0,
            "references": 0,
            "datasets": 0,
            "source_code": 0,
            "orgs": 0,
            "tools": 0,
        }

        for paper in documents:
            logger.debug(f"Ingesting paper {paper.id} with extracted entities")

            try:
                # 1. Build basic citation network (paper, authors)
                paper_stats = self.graph_store.build_citation_network(paper)
                stats["papers"] += paper_stats.get("papers", 0)
                stats["authors"] += paper_stats.get("authors", 0)

                # 2. Create citation edges from extracted references
                # Find references for this specific paper
                paper_references = [
                    r for r in all_references
                    if r.source_paper_id == paper.id and r.title  # Filter by source paper and validate
                ]

                for reference in paper_references:
                    try:
                        # Use ArXiv ID if available, otherwise generate ID from title
                        if reference.arxiv_id:
                            cited_paper_id = reference.arxiv_id.replace(".", "_")
                        elif reference.doi:
                            # Use DOI as ID
                            import hashlib
                            cited_paper_id = f"doi_{hashlib.md5(reference.doi.encode()).hexdigest()[:16]}"
                        else:
                            # Use hash of title as ID
                            import hashlib
                            cited_paper_id = f"ref_{hashlib.md5(reference.title.encode()).hexdigest()[:16]}"

                        # Create citation edge (will create placeholder if cited paper doesn't exist)
                        self.graph_store.create_citation_edge(
                            citing_paper_id=paper.id,
                            cited_paper_id=cited_paper_id,
                            cited_paper_title=reference.title,
                            cited_paper_arxiv_id=reference.arxiv_id,
                            metadata={
                                "extraction_method": "llm_structured",
                                "reference_year": reference.year,
                                "reference_venue": reference.venue,
                            }
                        )
                        stats["citations"] += 1
                    except Exception as e:
                        logger.debug(f"Failed to create citation edge for reference {reference.title}: {e}")

                logger.debug(f"Created {stats['citations']} citation edges for paper {paper.id}")

                # 3. Ingest Concepts (from ConceptExtractionStage - full Concept objects)
                paper_concepts = [c for c in all_concepts if c.label]  # Filter valid concepts
                for concept in paper_concepts:
                    try:
                        concept_key = self.graph_store.insert_concept(
                            concept_name=concept.label,
                            description=concept.description,
                            concept_type=concept.type,
                            context=concept.context,
                            metadata={"extracted_from": paper.id}
                        )
                        # Create edge from paper to concept
                        self.graph_store.create_concept_edge(
                            paper_id=paper.id,
                            concept_key=concept_key,
                            metadata={"extraction_method": "llm_structured"}
                        )
                        stats["concepts"] += 1

                        # Create concept-to-concept relationships
                        if concept.related_concepts:
                            for related_name in concept.related_concepts:
                                try:
                                    related_key = self.graph_store.insert_concept(
                                        concept_name=related_name,
                                        metadata={"extracted_from": paper.id}
                                    )
                                    self.graph_store.create_concept_relation_edge(
                                        from_concept_key=concept_key,
                                        to_concept_key=related_key,
                                        relationship_type="related",
                                        metadata={"source_paper": paper.id}
                                    )
                                    stats["concept_relations"] += 1
                                except Exception as e:
                                    logger.debug(f"Failed to create concept relation: {e}")

                    except Exception as e:
                        logger.warning(f"Failed to insert concept {concept.label}: {e}")

                # 4. Ingest References as separate nodes (from ReferenceExtractionStage)
                paper_references = [
                    r for r in all_references
                    if r.source_paper_id == paper.id and r.title  # Filter by source paper and validate
                ]
                for reference in paper_references:
                    try:
                        ref_key = self.graph_store.insert_reference(
                            title=reference.title,
                            authors=reference.authors,
                            year=reference.year,
                            venue=reference.venue,
                            arxiv_id=reference.arxiv_id,
                            doi=reference.doi,
                            url=reference.url,
                            metadata={"extracted_from": paper.id}
                        )
                        # Create edge from paper to reference
                        self.graph_store.create_reference_edge(
                            paper_id=paper.id,
                            reference_key=ref_key,
                            metadata={"extraction_method": "llm_structured"}
                        )
                        stats["references"] += 1
                    except Exception as e:
                        logger.warning(f"Failed to insert reference {reference.title}: {e}")

                # 5. Ingest Datasets (from DatasetExtractionStage)
                paper_datasets = [d for d in all_datasets if d.name]  # Filter valid datasets
                for dataset in paper_datasets:
                    try:
                        dataset_key = self.graph_store.insert_dataset(
                            name=dataset.name,
                            description=dataset.description,
                            url=dataset.url,
                            license=dataset.license,
                            labeled=dataset.labeled,
                            metadata={"extracted_from": paper.id}
                        )
                        # Create edge from paper to dataset
                        self.graph_store.create_dataset_edge(
                            paper_id=paper.id,
                            dataset_key=dataset_key,
                            relationship_type="uses",
                            metadata={"extraction_method": "llm_structured"}
                        )
                        stats["datasets"] += 1
                    except Exception as e:
                        logger.warning(f"Failed to insert dataset {dataset.name}: {e}")

                # 6. Ingest Source Code (from paper metadata or CodeExtractionStage)
                if paper.metadata:
                    code_links = paper.metadata.get("code_links", [])
                    for code_link in code_links:
                        try:
                            # Extract URL and language if available
                            url = code_link.get("url") if isinstance(code_link, dict) else str(code_link)
                            if url:
                                code_key = self.graph_store.insert_source_code(
                                    url=url,
                                    language=code_link.get("language") if isinstance(code_link, dict) else None,
                                    description=code_link.get("description") if isinstance(code_link, dict) else None,
                                    metadata={"extracted_from": paper.id}
                                )
                                # Create edge from paper to source code
                                self.graph_store.create_code_edge(
                                    paper_id=paper.id,
                                    code_key=code_key,
                                    metadata={"extraction_method": "regex"}
                                )
                                stats["source_code"] += 1
                        except Exception as e:
                            logger.warning(f"Failed to insert source code: {e}")

                    # 7. Ingest simple extracted entities (from EntityExtractionStage)
                    # Organizations
                    organizations = paper.metadata.get("extracted_organizations", [])
                    for org in organizations:
                        try:
                            org_key = self.graph_store.insert_concept(
                                concept_name=org,
                                concept_type="organization",
                                metadata={"extracted_from": paper.id}
                            )
                            self.graph_store.create_concept_edge(
                                paper_id=paper.id,
                                concept_key=org_key,
                                metadata={"relationship": "affiliated_with"}
                            )
                            stats["orgs"] += 1
                        except Exception as e:
                            logger.debug(f"Failed to insert organization {org}: {e}")

                    # Tools
                    tools = paper.metadata.get("extracted_tools", [])
                    for tool in tools:
                        try:
                            tool_key = self.graph_store.insert_concept(
                                concept_name=tool,
                                concept_type="tool",
                                metadata={"extracted_from": paper.id}
                            )
                            self.graph_store.create_concept_edge(
                                paper_id=paper.id,
                                concept_key=tool_key,
                                metadata={"relationship": "uses_tool"}
                            )
                            stats["tools"] += 1
                        except Exception as e:
                            logger.debug(f"Failed to insert tool {tool}: {e}")

                logger.debug(
                    f"Successfully ingested paper {paper.id}: "
                    f"{paper_stats.get('authors', 0)} authors, "
                    f"{stats['concepts']} concepts, "
                    f"{stats['references']} references, "
                    f"{stats['datasets']} datasets, "
                    f"{stats['source_code']} code repos"
                )

            except Exception as e:
                logger.error(f"Failed to ingest paper {paper.id} into graph: {e}")
                if context:
                    context.add_error(self.name, f"Failed to ingest {paper.id}: {str(e)}")
                continue

        logger.info(
            f"Graph ingestion complete: "
            f"{stats['papers']} papers, "
            f"{stats['authors']} authors, "
            f"{stats['citations']} citations, "
            f"{stats['concepts']} concepts ({stats['concept_relations']} relations), "
            f"{stats['references']} references, "
            f"{stats['datasets']} datasets, "
            f"{stats['source_code']} code repos, "
            f"{stats['orgs']} organizations, "
            f"{stats['tools']} tools"
        )

        if context:
            context.set_stage_output(self.name, {
                "papers_ingested": stats["papers"],
                "authors_inserted": stats["authors"],
                "citations_created": stats["citations"],
                "concepts_inserted": stats["concepts"],
                "concept_relations_created": stats["concept_relations"],
                "references_inserted": stats["references"],
                "datasets_inserted": stats["datasets"],
                "source_code_inserted": stats["source_code"],
                "organizations_inserted": stats["orgs"],
                "tools_inserted": stats["tools"],
                "documents_processed": len(documents)
            })

        return documents

    async def cleanup(self) -> None:
        """Clean up resources."""
        if self.graph_store:
            logger.info("Closing ArangoDB graph store connection")
            self.graph_store.close()
