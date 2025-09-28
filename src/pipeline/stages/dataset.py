"""Dataset extraction stage for identifying datasets in research papers."""

import re
from typing import List, Optional, Dict, Any, Set
from urllib.parse import urlparse

from src.types.pipeline.stage import PipelineStage
from src.types.pipeline.context import PipelineContext
from src.types.document import Document
from src.types.documents.paper import ArxivDocument, DatasetLink
from src.logger import get_logger

logger = get_logger(__name__)


class DatasetExtractionStage(PipelineStage):
    """Stage that extracts dataset references from ArXiv papers."""

    # Common dataset repositories and platforms
    DATASET_PLATFORMS = {
        'huggingface.co': 'huggingface',
        'kaggle.com': 'kaggle',
        'zenodo.org': 'zenodo',
        'github.com': 'github',
        'gitlab.com': 'gitlab',
        'openml.org': 'openml',
        'tensorflow.org/datasets': 'tensorflow',
        'paperswithcode.com': 'paperswithcode',
        'physionet.org': 'physionet',
        'data.gov': 'datagov',
        'archive.ics.uci.edu': 'uci',
        'drive.google.com': 'googledrive',
        'dropbox.com': 'dropbox'
    }

    # Common ML/AI dataset names with their typical names/aliases
    KNOWN_DATASETS = {
        # Computer Vision datasets
        'ImageNet': ['imagenet', 'ilsvrc', 'imagenet-1k', 'imagenet1k'],
        'COCO': ['coco', 'ms-coco', 'mscoco', 'coco2014', 'coco2017'],
        'CIFAR': ['cifar', 'cifar-10', 'cifar-100', 'cifar10', 'cifar100'],
        'MNIST': ['mnist', 'fashion-mnist', 'fashionmnist', 'emnist'],
        'Pascal VOC': ['pascal', 'pascal-voc', 'voc2007', 'voc2012', 'pascal voc'],
        'Cityscapes': ['cityscapes', 'cityscape'],
        'ADE20K': ['ade20k', 'ade20k-150', 'ade'],
        'OpenImages': ['open-images', 'openimages', 'open images'],
        'KITTI': ['kitti', 'kitti-stereo', 'kitti-flow'],
        'CelebA': ['celeba', 'celeb-a', 'celebahq', 'celeba-hq'],

        # NLP datasets
        'GLUE': ['glue', 'superglue', 'super-glue'],
        'SQuAD': ['squad', 'squad1.1', 'squad2.0', 'squadv1', 'squadv2'],
        'Common Crawl': ['common-crawl', 'commoncrawl', 'cc-news'],
        'Wikipedia': ['wikipedia', 'wiki', 'enwiki'],
        'BookCorpus': ['bookcorpus', 'book-corpus', 'books'],
        'OpenWebText': ['openwebtext', 'webtext', 'owt'],
        'BERT Datasets': ['bert', 'roberta', 'bert-base', 'bert-large'],
        'WMT': ['wmt', 'wmt14', 'wmt16', 'wmt17', 'wmt18', 'wmt19'],
        'CoNLL': ['conll', 'conll2003', 'conll2000', 'conll-2003'],
        'Penn Treebank': ['penn-treebank', 'ptb', 'penn treebank'],
        'SST': ['sst', 'sst-2', 'sst-5', 'stanford sentiment'],
        'IMDB': ['imdb', 'imdb-reviews', 'imdb reviews'],

        # Medical/Healthcare datasets
        'MIMIC': ['mimic', 'mimic-iii', 'mimic-iv', 'mimiciii', 'mimiciv'],
        'CheXpert': ['chexpert', 'chex-pert'],
        'NIH Chest X-ray': ['nih-chest', 'chest-xray', 'chestx-ray8'],

        # Audio datasets
        'LibriSpeech': ['librispeech', 'libri-speech', 'libri'],
        'AudioSet': ['audioset', 'audio-set'],
        'VoxCeleb': ['voxceleb', 'voxceleb1', 'voxceleb2'],
        'ESC-50': ['esc50', 'esc-50'],

        # Video datasets
        'Kinetics': ['kinetics', 'kinetics-400', 'kinetics-600', 'kinetics400'],
        'UCF101': ['ucf101', 'ucf-101'],
        'ActivityNet': ['activitynet', 'activity-net'],
        'YouTube-8M': ['youtube8m', 'youtube-8m', 'yt8m'],

        # Graph datasets
        'Cora': ['cora', 'cora-ml'],
        'PubMed': ['pubmed', 'pubmed-diabetes'],
        'CiteSeer': ['citeseer', 'cite-seer'],
        'OGB': ['ogb', 'open-graph-benchmark'],

        # Reinforcement Learning
        'Atari': ['atari', 'atari-2600', 'arcade-learning'],
        'MuJoCo': ['mujoco', 'mu-jo-co'],
        'OpenAI Gym': ['gym', 'openai-gym', 'gymnasium']
    }

    # Dataset URL patterns
    URL_PATTERNS = [
        r'https?://[^\s<>"{}|\\^`\[\]]+(?:dataset|data|corpus|benchmark)[^\s<>"{}|\\^`\[\]]*',
        r'https?://(?:huggingface\.co|kaggle\.com|zenodo\.org)/[^\s<>"{}|\\^`\[\]]+',
        r'https?://github\.com/[^\s<>"{}|\\^`\[\]]*/(?:data|dataset|corpus)[^\s<>"{}|\\^`\[\]]*',
        r'https?://[^\s<>"{}|\\^`\[\]]+\.(?:csv|json|parquet|tfrecord|hdf5|h5)',
    ]

    # Context patterns for dataset mentions
    CONTEXT_PATTERNS = [
        r'(?:trained|trained on|evaluated on|tested on|fine-tuned on|pretrained on)\s+(?:the\s+)?([A-Z][A-Za-z0-9\-\s]+?)(?:\s+dataset|\s+corpus|\s+benchmark)?',
        r'(?:dataset|corpus|benchmark)(?:\s+called|\s+named)?\s+([A-Z][A-Za-z0-9\-\s]+)',
        r'(?:use|using|used)\s+(?:the\s+)?([A-Z][A-Za-z0-9\-\s]+?)(?:\s+dataset|\s+corpus|\s+benchmark)',
        r'(?:on|from)\s+(?:the\s+)?([A-Z][A-Za-z0-9\-\s]+?)(?:\s+dataset|\s+corpus|\s+benchmark)',
        r'([A-Z][A-Za-z0-9\-\s]+?)\s+(?:dataset|corpus|benchmark|collection)',
        r'(?:download|available at|obtained from|accessed from)\s+([A-Za-z0-9\-\s]+)',
    ]

    def __init__(self, name: Optional[str] = None, **config):
        """
        Initialize the dataset extraction stage.

        Args:
            name: Optional stage name
            **config: Additional configuration
        """
        super().__init__(name or "DatasetExtractionStage", **config)
        self.min_confidence = config.get('min_confidence', 0.3)
        self.extract_urls = config.get('extract_urls', True)
        self.extract_known_datasets = config.get('extract_known_datasets', True)
        self.extract_custom_datasets = config.get('extract_custom_datasets', True)

    async def process(
        self,
        documents: List[Document],
        context: Optional[PipelineContext] = None
    ) -> List[Document]:
        """
        Process documents to extract dataset references.

        Args:
            documents: Input documents to process
            context: Optional pipeline context

        Returns:
            Documents with extracted dataset information
        """
        logger.info(f"Extracting datasets from {len(documents)} documents")

        processed_docs = []
        total_datasets_found = 0

        for doc in documents:
            if not isinstance(doc, ArxivDocument):
                logger.warning(f"Skipping non-ArxivDocument: {type(doc).__name__}")
                processed_docs.append(doc)
                continue

            try:
                # Extract datasets from the document
                datasets_found = await self._extract_datasets(doc)
                total_datasets_found += len(datasets_found)

                # Add unique datasets to the document
                existing_urls = {link.url for link in doc.dataset_links if link.url}
                existing_names = {link.name for link in doc.dataset_links if link.name}

                for dataset in datasets_found:
                    # Check if this dataset is already added
                    if dataset.url and dataset.url in existing_urls:
                        continue
                    if dataset.name and dataset.name in existing_names:
                        continue

                    doc.dataset_links.append(dataset)

                logger.debug(
                    f"Found {len(datasets_found)} datasets in document "
                    f"{doc.arxiv_id or doc.id}"
                )

                processed_docs.append(doc)

            except Exception as e:
                logger.error(f"Failed to extract datasets from document: {e}")
                if context:
                    context.add_error(self.name, str(e))
                processed_docs.append(doc)

        logger.info(
            f"Dataset extraction complete: found {total_datasets_found} "
            f"total dataset references"
        )

        if context:
            context.set_stage_output(self.name, {
                "total_datasets_found": total_datasets_found,
                "documents_processed": len(documents)
            })

        return processed_docs

    async def _extract_datasets(self, doc: ArxivDocument) -> List[DatasetLink]:
        """
        Extract dataset references from a document.

        Args:
            doc: ArxivDocument to analyze

        Returns:
            List of extracted DatasetLink objects
        """
        datasets: List[DatasetLink] = []
        content = doc.content.lower() if doc.content else ""

        # Also check abstract for dataset mentions
        if doc.abstract:
            content = doc.abstract + "\n\n" + content

        # Extract dataset URLs
        if self.extract_urls:
            url_datasets = self._extract_dataset_urls(doc.content or "")
            datasets.extend(url_datasets)

        # Extract known dataset names
        if self.extract_known_datasets:
            known_datasets = self._extract_known_datasets(content)
            datasets.extend(known_datasets)

        # Extract custom/mentioned datasets
        if self.extract_custom_datasets:
            custom_datasets = self._extract_custom_datasets(doc.content or "")
            datasets.extend(custom_datasets)

        # Deduplicate while preserving order
        seen: Set[str] = set()
        unique_datasets: List[DatasetLink] = []

        for dataset in datasets:
            # Create a unique key for deduplication
            key = f"{dataset.name or ''}-{dataset.url or ''}-{dataset.dataset_type or ''}"
            if key not in seen:
                seen.add(key)
                unique_datasets.append(dataset)

        return unique_datasets

    def _extract_dataset_urls(self, content: str) -> List[DatasetLink]:
        """
        Extract dataset URLs from content.

        Args:
            content: Text content to search

        Returns:
            List of DatasetLink objects with URLs
        """
        datasets: List[DatasetLink] = []

        for pattern in self.URL_PATTERNS:
            matches = re.finditer(pattern, content, re.IGNORECASE)
            for match in matches:
                url = match.group(0)
                dataset_type = self._identify_platform(url)

                # Try to extract dataset name from URL
                name = self._extract_name_from_url(url)

                datasets.append(DatasetLink(
                    url=url,
                    name=name,
                    dataset_type=dataset_type,
                    description=f"Dataset URL found in paper"
                ))

        return datasets

    def _extract_known_datasets(self, content: str) -> List[DatasetLink]:
        """
        Extract mentions of known datasets.

        Args:
            content: Text content to search (should be lowercase)

        Returns:
            List of DatasetLink objects for known datasets
        """
        datasets: List[DatasetLink] = []

        for dataset_name, aliases in self.KNOWN_DATASETS.items():
            for alias in aliases:
                # Create pattern to match the dataset name with word boundaries
                pattern = r'\b' + re.escape(alias) + r'\b'
                if re.search(pattern, content, re.IGNORECASE):
                    # Check context to increase confidence
                    context_pattern = rf'(?:dataset|corpus|benchmark|trained on|evaluated on|tested on|using)\s*{{0,10}}\b{re.escape(alias)}\b'
                    has_context = bool(re.search(context_pattern, content, re.IGNORECASE))

                    description = f"Well-known dataset"
                    if has_context:
                        description += " (high confidence based on context)"

                    datasets.append(DatasetLink(
                        url=None,
                        name=dataset_name,
                        dataset_type='standard',
                        description=description
                    ))
                    break  # Found this dataset, no need to check other aliases

        return datasets

    def _extract_custom_datasets(self, content: str) -> List[DatasetLink]:
        """
        Extract custom or less common dataset mentions using context patterns.

        Args:
            content: Text content to search

        Returns:
            List of DatasetLink objects for custom datasets
        """
        datasets: List[DatasetLink] = []
        found_names: Set[str] = set()

        for pattern in self.CONTEXT_PATTERNS:
            matches = re.finditer(pattern, content, re.IGNORECASE | re.MULTILINE)
            for match in matches:
                if match.groups():
                    name = match.group(1).strip()

                    # Clean up the name
                    name = re.sub(r'\s+', ' ', name)  # Normalize whitespace
                    name = name.rstrip('.,;:')  # Remove trailing punctuation

                    # Filter out too short or too long names
                    if len(name) < 3 or len(name) > 50:
                        continue

                    # Filter out common words that aren't datasets
                    if name.lower() in {'the', 'our', 'this', 'that', 'these', 'those',
                                       'new', 'novel', 'proposed', 'large', 'small'}:
                        continue

                    # Check if this looks like a dataset name (has capitals, numbers, or dashes)
                    if not re.search(r'[A-Z0-9\-]', name):
                        continue

                    if name not in found_names:
                        found_names.add(name)
                        datasets.append(DatasetLink(
                            url=None,
                            name=name,
                            dataset_type='custom',
                            description="Dataset mentioned in paper context"
                        ))

        return datasets

    def _identify_platform(self, url: str) -> str:
        """
        Identify the platform/type from a URL.

        Args:
            url: URL to analyze

        Returns:
            Platform type string
        """
        parsed = urlparse(url.lower())
        domain = parsed.netloc

        for platform_domain, platform_type in self.DATASET_PLATFORMS.items():
            if platform_domain in domain:
                return platform_type

        # Check file extension
        if url.endswith(('.csv', '.tsv')):
            return 'tabular'
        elif url.endswith(('.json', '.jsonl')):
            return 'json'
        elif url.endswith(('.parquet', '.pq')):
            return 'parquet'
        elif url.endswith(('.tfrecord', '.tfrecords')):
            return 'tensorflow'
        elif url.endswith(('.hdf5', '.h5')):
            return 'hdf5'

        return 'web'

    def _extract_name_from_url(self, url: str) -> Optional[str]:
        """
        Try to extract a dataset name from a URL.

        Args:
            url: URL to parse

        Returns:
            Extracted name or None
        """
        parsed = urlparse(url)
        path = parsed.path

        # For HuggingFace datasets
        if 'huggingface.co' in parsed.netloc:
            parts = path.strip('/').split('/')
            if len(parts) >= 2 and parts[0] == 'datasets':
                return '/'.join(parts[1:3]) if len(parts) > 2 else parts[1]

        # For Kaggle datasets
        if 'kaggle.com' in parsed.netloc:
            parts = path.strip('/').split('/')
            if len(parts) >= 2:
                return '/'.join(parts[-2:])

        # For GitHub repos
        if 'github.com' in parsed.netloc:
            parts = path.strip('/').split('/')
            if len(parts) >= 2:
                repo_name = parts[1]
                if 'data' in repo_name.lower() or 'dataset' in repo_name.lower():
                    return repo_name

        # Generic: try to extract from filename or last path component
        path_parts = path.strip('/').split('/')
        if path_parts:
            last_part = path_parts[-1]
            # Remove file extension
            name = re.sub(r'\.[^.]+$', '', last_part)
            if name and len(name) > 2:
                return name

        return None