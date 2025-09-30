"""Entity extraction stage for extracting NER entities from papers."""

import re
from typing import List, Optional, Set
from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.documents.paper import Paper
from src.logger import get_logger

logger = get_logger(__name__)


class EntityExtractionStage(PipelineStage):
    """
    Stage that extracts named entities from papers for knowledge graph construction.

    Extracts:
    - Authors (already in Paper.authors, but ensures consistency)
    - Concepts/Topics (technical terms, methods, algorithms)
    - Organizations (universities, research labs, companies)
    - Software/Tools (frameworks, libraries mentioned)
    """

    def __init__(self, name: Optional[str] = None):
        """Initialize the entity extraction stage."""
        super().__init__(name or "EntityExtractionStage")

        # Compile regex patterns for entity extraction
        self._compile_patterns()

        # Known concepts/methods in ML/AI
        self._known_concepts = {
            # Deep Learning
            "neural network", "deep learning", "convolutional neural network", "cnn",
            "recurrent neural network", "rnn", "lstm", "gru", "transformer",
            "attention mechanism", "self-attention", "multi-head attention",
            "generative adversarial network", "gan", "variational autoencoder", "vae",
            "autoencoder", "encoder-decoder",

            # Training & Optimization
            "gradient descent", "stochastic gradient descent", "sgd", "adam", "adamw",
            "backpropagation", "batch normalization", "layer normalization",
            "dropout", "regularization", "weight decay", "learning rate",

            # Computer Vision
            "object detection", "image classification", "semantic segmentation",
            "instance segmentation", "image generation", "super resolution",
            "optical flow", "pose estimation", "face recognition",

            # NLP
            "natural language processing", "nlp", "language model", "large language model", "llm",
            "bert", "gpt", "tokenization", "word embedding", "word2vec",
            "sentiment analysis", "named entity recognition", "ner",
            "machine translation", "question answering",

            # Reinforcement Learning
            "reinforcement learning", "q-learning", "policy gradient",
            "deep q-network", "dqn", "actor-critic", "ppo", "ddpg",

            # ML General
            "supervised learning", "unsupervised learning", "semi-supervised learning",
            "transfer learning", "few-shot learning", "zero-shot learning",
            "meta-learning", "ensemble learning", "federated learning",
            "active learning", "contrastive learning",

            # Evaluation
            "cross-validation", "accuracy", "precision", "recall", "f1 score",
            "auc", "roc curve", "confusion matrix", "mean squared error", "mse",
        }

        # Known frameworks and tools
        self._known_tools = {
            "pytorch", "tensorflow", "keras", "jax", "mxnet", "caffe",
            "scikit-learn", "sklearn", "pandas", "numpy", "scipy",
            "hugging face", "transformers", "spacy", "nltk",
            "opencv", "pillow", "matplotlib", "seaborn",
            "jupyter", "colab", "wandb", "tensorboard",
        }

        # Known organizations (universities, companies, research labs)
        self._known_orgs = {
            "google", "deepmind", "openai", "meta", "facebook", "microsoft",
            "nvidia", "intel", "ibm", "amazon", "anthropic",
            "stanford", "mit", "berkeley", "cmu", "oxford", "cambridge",
            "eth zurich", "tsinghua", "peking university",
        }

    def _compile_patterns(self):
        """Compile regex patterns for entity extraction."""
        # Pattern for technical terms (capitalized phrases or acronyms)
        self.concept_pattern = re.compile(
            r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3}|[A-Z]{2,})\b'
        )

        # Pattern for methods/algorithms (often lowercase technical terms)
        self.method_pattern = re.compile(
            r'\b([a-z]+[-_][a-z]+(?:[-_][a-z]+)*)\b'  # hyphenated or underscored terms
        )

        # Pattern for organizations (usually capitalized, may include "University", "Lab", etc.)
        self.org_pattern = re.compile(
            r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*(?:\s+(?:University|Institute|Laboratory|Lab|Research|Corp|Inc|LLC|Ltd)))\b'
        )

        # Pattern for software/framework mentions
        self.tool_pattern = re.compile(
            r'\b((?:[A-Z][a-z]*){2,}|[a-z]+(?:-[a-z]+)+)\b'
        )

    async def process(
        self,
        documents: List[Paper],
        context: Optional[PipelineContext] = None
    ) -> List[Paper]:
        """
        Process papers to extract entities for knowledge graph.

        Args:
            documents: List of Papers to process
            context: Optional pipeline context

        Returns:
            List of processed papers with extracted entities in metadata
        """
        logger.info(f"Processing {len(documents)} papers for entity extraction")

        processed_docs = []
        total_concepts = 0
        total_orgs = 0
        total_tools = 0

        for paper in documents:
            logger.debug(f"Extracting entities from paper {paper.id}")

            try:
                # Combine title, abstract, and content for entity extraction
                # Handle None values safely
                title = paper.title or ""
                abstract = paper.abstract or ""
                content = paper.content or ""
                text = f"{title} {abstract} {content}"

                # Extract different entity types
                concepts = self._extract_concepts(text, paper)
                organizations = self._extract_organizations(text, paper)
                tools = self._extract_tools(text, paper)
            except Exception as e:
                logger.error(f"Failed to extract entities from paper {paper.id}: {e}", exc_info=True)
                # Set empty defaults
                concepts = set()
                organizations = set()
                tools = set()

            # Store in paper metadata
            if not paper.metadata:
                paper.metadata = {}

            paper.metadata["extracted_concepts"] = list(concepts)
            paper.metadata["extracted_organizations"] = list(organizations)
            paper.metadata["extracted_tools"] = list(tools)

            total_concepts += len(concepts)
            total_orgs += len(organizations)
            total_tools += len(tools)

            logger.debug(
                f"Extracted from {paper.id}: "
                f"{len(concepts)} concepts, "
                f"{len(organizations)} organizations, "
                f"{len(tools)} tools"
            )

            processed_docs.append(paper)

        logger.info(
            f"Entity extraction complete: "
            f"{total_concepts} concepts, "
            f"{total_orgs} organizations, "
            f"{total_tools} tools from {len(documents)} papers"
        )

        if context:
            context.set_stage_output(self.name, {
                "total_concepts": total_concepts,
                "total_organizations": total_orgs,
                "total_tools": total_tools,
                "documents_processed": len(documents)
            })

        return processed_docs

    def _extract_concepts(self, text: str, paper: Paper) -> Set[str]:
        """Extract technical concepts and methods from text."""
        concepts = set()
        text_lower = text.lower()

        # Extract known concepts
        for concept in self._known_concepts:
            if concept in text_lower:
                concepts.add(concept)

        # Extract from paper categories (ArXiv categories are good concept indicators)
        if paper.categories:
            for category in paper.categories:
                # Extract main category (e.g., "cs.LG" -> "machine learning")
                category_concepts = self._category_to_concept(category)
                concepts.update(category_concepts)

        # Extract capitalized technical terms (but filter common words)
        capitalized_terms = self.concept_pattern.findall(text)
        common_words = {
            "The", "This", "These", "That", "Those", "We", "Our", "Their",
            "Figure", "Table", "Section", "Algorithm", "Equation", "Appendix",
            "Introduction", "Conclusion", "Results", "Methods", "Discussion",
            "Abstract", "References", "Acknowledgments"
        }

        for term in capitalized_terms:
            term_normalized = term.lower()
            # Keep if it appears multiple times and isn't a common word
            if (term not in common_words and
                len(term) > 3 and
                text_lower.count(term_normalized) >= 2):
                concepts.add(term_normalized)

        # Extract hyphenated/underscored method names
        method_terms = self.method_pattern.findall(text_lower)
        for term in method_terms:
            if len(term) > 5:  # Minimum length to avoid noise
                concepts.add(term)

        return concepts

    def _extract_organizations(self, text: str, paper: Paper) -> Set[str]:
        """Extract organization names from text."""
        organizations = set()
        text_lower = text.lower()

        # Extract known organizations
        for org in self._known_orgs:
            if org in text_lower:
                organizations.add(org)

        # Extract organizations matching pattern (University, Lab, etc.)
        org_matches = self.org_pattern.findall(text)
        for org in org_matches:
            if len(org) > 10:  # Avoid short spurious matches
                organizations.add(org.lower())

        # Extract from author affiliations if available in metadata
        if paper.metadata and "author_affiliations" in paper.metadata:
            for affiliation in paper.metadata["author_affiliations"]:
                if isinstance(affiliation, str):
                    organizations.add(affiliation.lower())

        return organizations

    def _extract_tools(self, text: str, paper: Paper) -> Set[str]:
        """Extract software tools and frameworks from text."""
        tools = set()
        text_lower = text.lower()

        # Extract known tools
        for tool in self._known_tools:
            if tool in text_lower:
                tools.add(tool)

        # Check code_links for framework indicators
        if paper.code_links:
            for code_link in paper.code_links:
                if code_link.url:
                    url_lower = code_link.url.lower()
                    # Detect frameworks from repository URLs
                    if "pytorch" in url_lower or "torch" in url_lower:
                        tools.add("pytorch")
                    if "tensorflow" in url_lower or "tf-" in url_lower:
                        tools.add("tensorflow")
                    if "keras" in url_lower:
                        tools.add("keras")
                    if "jax" in url_lower:
                        tools.add("jax")
                    if "huggingface" in url_lower or "transformers" in url_lower:
                        tools.add("transformers")

        return tools

    def _category_to_concept(self, category: str) -> Set[str]:
        """Map ArXiv categories to concept names."""
        category_map = {
            "cs.LG": {"machine learning", "supervised learning"},
            "cs.CV": {"computer vision", "image processing"},
            "cs.CL": {"natural language processing", "nlp", "computational linguistics"},
            "cs.AI": {"artificial intelligence"},
            "cs.NE": {"neural networks", "evolutionary computation"},
            "cs.RO": {"robotics"},
            "stat.ML": {"machine learning", "statistical learning"},
            "cs.IR": {"information retrieval"},
            "cs.CR": {"cryptography", "security"},
            "cs.DB": {"database systems"},
        }

        # Extract category prefix (e.g., "cs.LG" from "cs.LG")
        category_key = category.split()[0] if " " in category else category
        return category_map.get(category_key, set())