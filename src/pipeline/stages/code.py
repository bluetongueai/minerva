"""Code extraction stage for identifying and extracting code references from academic papers."""

import re
from typing import List, Optional, Dict, Any, Set, Tuple
from urllib.parse import urlparse

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.documents.paper import ArxivDocument, CodeLink
from src.logger import get_logger

logger = get_logger(__name__)


class CodeExtractionStage(PipelineStage):
    """Stage that extracts code implementation references from ArXiv papers."""

    # Common code repository patterns
    CODE_REPO_PATTERNS = [
        # GitHub/GitLab/Bitbucket patterns
        r'(?:https?://)?(?:www\.)?github\.com/[\w\-\.]+/[\w\-\.]+/?(?:[\w\-\./]*)?',
        r'(?:https?://)?(?:www\.)?gitlab\.com/[\w\-\.]+/[\w\-\.]+/?(?:[\w\-\./]*)?',
        r'(?:https?://)?(?:www\.)?bitbucket\.org/[\w\-\.]+/[\w\-\.]+/?(?:[\w\-\./]*)?',

        # Short GitHub references
        r'github:[\w\-\.]+/[\w\-\.]+',

        # Google Colab notebooks
        r'(?:https?://)?colab\.research\.google\.com/(?:github|drive)/[\w\-\./\?\=]+',

        # Kaggle notebooks/datasets
        r'(?:https?://)?(?:www\.)?kaggle\.com/(?:code|datasets)/[\w\-\.]+/[\w\-\.]+',

        # HuggingFace models/spaces
        r'(?:https?://)?huggingface\.co/[\w\-\.]+/?[\w\-\.]*',

        # ArXiv code tabs
        r'(?:https?://)?arxiv\.org/abs/[\d\.]+v?\d*#code',

        # Papers with Code
        r'(?:https?://)?paperswithcode\.com/paper/[\w\-]+',

        # Zenodo/Figshare for code archives
        r'(?:https?://)?(?:www\.)?zenodo\.org/record/\d+',
        r'(?:https?://)?(?:www\.)?figshare\.com/articles/[\w/]+/\d+',
    ]

    # Code-related keywords and phrases
    CODE_KEYWORDS = [
        # Implementation references
        r'(?:our|the)?\s*(?:source\s*)?code\s*(?:is|are)?\s*(?:publicly\s*)?available',
        r'(?:implementation|code)\s*(?:can\s*be\s*)?found',
        r'(?:code|implementation)\s*(?:is\s*)?released',
        r'(?:source\s*)?code\s*(?:will\s*be\s*)?(?:released|available|published)',
        r'(?:pytorch|tensorflow|jax|keras)\s*implementation',

        # Repository references
        r'(?:github|gitlab|bitbucket)\s*(?:repository|repo)',
        r'(?:code\s*)?repository',
        r'(?:project|code)\s*(?:home)?page',

        # Notebook references
        r'(?:jupyter|colab)\s*notebook',
        r'(?:demo|interactive)\s*notebook',

        # Framework/library mentions
        r'implemented\s*(?:in|using)\s*(?:pytorch|tensorflow|jax|keras|scikit-learn)',
        r'built\s*(?:on|with|using)',
        r'based\s*on\s*(?:the\s*)?(?:pytorch|tensorflow|jax|keras)',
    ]

    # Programming languages and frameworks
    LANGUAGES_FRAMEWORKS = {
        'python', 'pytorch', 'tensorflow', 'keras', 'jax', 'numpy', 'scipy',
        'scikit-learn', 'pandas', 'matplotlib', 'seaborn', 'opencv',
        'r', 'matlab', 'julia', 'c++', 'cuda', 'java', 'javascript',
        'rust', 'go', 'scala', 'swift', 'kotlin'
    }

    def __init__(
        self,
        extract_urls: bool = True,
        extract_keywords: bool = True,
        extract_languages: bool = True,
        confidence_threshold: float = 0.7,
        name: Optional[str] = None
    ):
        """
        Initialize the code extraction stage.

        Args:
            extract_urls: Whether to extract code repository URLs
            extract_keywords: Whether to extract code-related keywords
            extract_languages: Whether to identify programming languages
            confidence_threshold: Minimum confidence for including a code reference
            name: Optional stage name
        """
        super().__init__(name or "CodeExtractionStage")
        self.extract_urls = extract_urls
        self.extract_keywords = extract_keywords
        self.extract_languages = extract_languages
        self.confidence_threshold = confidence_threshold

        # Compile regex patterns
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        """Compile regex patterns for efficient matching."""
        self.url_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in self.CODE_REPO_PATTERNS
        ]
        self.keyword_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in self.CODE_KEYWORDS
        ]

    async def process(
        self,
        documents: List[ArxivDocument],
        context: Optional[PipelineContext] = None
    ) -> List[ArxivDocument]:
        """
        Process ArXiv documents to extract code references.

        Args:
            documents: List of ArxivDocument instances
            context: Optional pipeline context

        Returns:
            Updated documents with extracted code references
        """
        logger.info(f"Extracting code references from {len(documents)} documents")

        processed_count = 0
        total_code_links = 0

        for doc in documents:
            if not isinstance(doc, ArxivDocument):
                logger.warning(f"Skipping non-ArxivDocument: {type(doc).__name__}")
                continue

            # Extract code references from the document
            extracted_links = await self._extract_code_references(doc)

            # Add extracted links to the document
            for link in extracted_links:
                doc.add_code_link(
                    url=link['url'],
                    link_type=link['type'],
                    description=link.get('description')
                )

            if extracted_links:
                processed_count += 1
                total_code_links += len(extracted_links)
                logger.debug(f"Found {len(extracted_links)} code links in {doc.title or doc.arxiv_id}")

        logger.info(
            f"Processed {processed_count}/{len(documents)} documents, "
            f"found {total_code_links} code links"
        )

        if context:
            context.set_stage_output(self.name, {
                "processed_documents": processed_count,
                "total_code_links": total_code_links
            })

        return documents

    async def _extract_code_references(self, doc: ArxivDocument) -> List[Dict[str, Any]]:
        """
        Extract code references from a document.

        Args:
            doc: ArxivDocument to process

        Returns:
            List of extracted code references
        """
        references = []
        seen_urls = set()

        # Combine content sources for analysis
        text_sources = [
            doc.content,
            doc.abstract,
            doc.metadata.get('acknowledgments', ''),
            doc.metadata.get('footnotes', ''),
        ]

        full_text = '\n'.join(filter(None, text_sources))

        if self.extract_urls:
            # Extract repository URLs
            urls = self._extract_urls(full_text)
            for url, link_type in urls:
                if url not in seen_urls:
                    seen_urls.add(url)
                    references.append({
                        'url': url,
                        'type': link_type,
                        'description': self._generate_description(url, link_type)
                    })

        if self.extract_keywords:
            # Find code-related keyword contexts
            keyword_contexts = self._extract_keyword_contexts(full_text)

            # Try to extract URLs from keyword contexts
            for context_text in keyword_contexts:
                context_urls = self._extract_urls(context_text)
                for url, link_type in context_urls:
                    if url not in seen_urls:
                        seen_urls.add(url)
                        references.append({
                            'url': url,
                            'type': link_type,
                            'description': self._extract_context_description(context_text)
                        })

        if self.extract_languages:
            # Identify programming languages mentioned
            languages = self._extract_languages(full_text)
            if languages:
                doc.metadata['programming_languages'] = list(languages)
                logger.debug(f"Identified languages: {', '.join(languages)}")

        # Check for code availability statements
        if self._has_code_availability_statement(full_text):
            doc.metadata['has_code_availability'] = True

        return references

    def _extract_urls(self, text: str) -> List[Tuple[str, str]]:
        """
        Extract repository URLs from text.

        Args:
            text: Text to search

        Returns:
            List of (url, type) tuples
        """
        urls = []

        for pattern in self.url_patterns:
            matches = pattern.finditer(text)
            for match in matches:
                url = match.group(0)

                # Clean up URL
                if not url.startswith('http'):
                    if 'github:' in url:
                        url = url.replace('github:', 'https://github.com/')
                    else:
                        url = 'https://' + url

                # Determine repository type
                link_type = self._determine_link_type(url)
                urls.append((url, link_type))

        return urls

    def _extract_keyword_contexts(self, text: str, window_size: int = 200) -> List[str]:
        """
        Extract text contexts around code-related keywords.

        Args:
            text: Text to search
            window_size: Characters to include around keyword

        Returns:
            List of context strings
        """
        contexts = []

        for pattern in self.keyword_patterns:
            matches = pattern.finditer(text)
            for match in matches:
                start = max(0, match.start() - window_size)
                end = min(len(text), match.end() + window_size)
                context = text[start:end].strip()
                contexts.append(context)

        return contexts

    def _extract_languages(self, text: str) -> Set[str]:
        """
        Extract programming languages mentioned in text.

        Args:
            text: Text to analyze

        Returns:
            Set of identified programming languages
        """
        languages = set()
        text_lower = text.lower()

        for lang in self.LANGUAGES_FRAMEWORKS:
            # Look for word boundaries to avoid false matches
            pattern = r'\b' + re.escape(lang) + r'\b'
            if re.search(pattern, text_lower, re.IGNORECASE):
                languages.add(lang)

        return languages

    def _has_code_availability_statement(self, text: str) -> bool:
        """
        Check if text contains a code availability statement.

        Args:
            text: Text to check

        Returns:
            True if code availability statement found
        """
        availability_patterns = [
            r'code\s*(?:is|will\s*be)\s*(?:made\s*)?(?:publicly\s*)?available',
            r'(?:source\s*)?code\s*availability',
            r'reproducibility\s*statement',
            r'(?:code|software)\s*and\s*data\s*availability',
        ]

        for pattern in availability_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True

        return False

    def _determine_link_type(self, url: str) -> str:
        """
        Determine the type of code repository from URL.

        Args:
            url: Repository URL

        Returns:
            Repository type string
        """
        url_lower = url.lower()

        if 'github.com' in url_lower:
            return 'github'
        elif 'gitlab.com' in url_lower:
            return 'gitlab'
        elif 'bitbucket.org' in url_lower:
            return 'bitbucket'
        elif 'colab.research.google.com' in url_lower:
            return 'colab'
        elif 'kaggle.com' in url_lower:
            return 'kaggle'
        elif 'huggingface.co' in url_lower:
            return 'huggingface'
        elif 'paperswithcode.com' in url_lower:
            return 'paperswithcode'
        elif 'zenodo.org' in url_lower:
            return 'zenodo'
        elif 'figshare.com' in url_lower:
            return 'figshare'
        elif 'arxiv.org' in url_lower:
            return 'arxiv'
        else:
            return 'webpage'

    def _generate_description(self, url: str, link_type: str) -> str:
        """
        Generate a description for a code link.

        Args:
            url: Repository URL
            link_type: Type of repository

        Returns:
            Description string
        """
        descriptions = {
            'github': 'GitHub repository',
            'gitlab': 'GitLab repository',
            'bitbucket': 'Bitbucket repository',
            'colab': 'Google Colab notebook',
            'kaggle': 'Kaggle notebook or dataset',
            'huggingface': 'HuggingFace model or space',
            'paperswithcode': 'Papers with Code entry',
            'zenodo': 'Zenodo archive',
            'figshare': 'Figshare archive',
            'arxiv': 'ArXiv paper with code',
            'webpage': 'Project webpage'
        }

        base_description = descriptions.get(link_type, 'Code resource')

        # Try to extract repo/project name from URL
        if link_type in ['github', 'gitlab', 'bitbucket']:
            parts = urlparse(url).path.strip('/').split('/')
            if len(parts) >= 2:
                return f"{base_description}: {parts[0]}/{parts[1]}"

        return base_description

    def _extract_context_description(self, context: str, max_length: int = 100) -> str:
        """
        Extract a description from context text.

        Args:
            context: Context text
            max_length: Maximum description length

        Returns:
            Extracted description
        """
        # Clean up context
        context = re.sub(r'\s+', ' ', context).strip()

        # Look for descriptive phrases
        desc_patterns = [
            r'(?:implementation|code)\s*(?:of|for)\s*([^.,;]+)',
            r'(?:our|the)\s*([^.,;]+)\s*(?:implementation|code)',
            r'(?:provides|contains|includes)\s*([^.,;]+)',
        ]

        for pattern in desc_patterns:
            match = re.search(pattern, context, re.IGNORECASE)
            if match:
                description = match.group(1).strip()
                if len(description) <= max_length:
                    return description
                return description[:max_length-3] + '...'

        # Fall back to truncated context
        if len(context) <= max_length:
            return context
        return context[:max_length-3] + '...'
