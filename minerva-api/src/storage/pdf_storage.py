"""Unified PDF storage with deduplication and organization."""

import hashlib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

from src.logger import get_logger

logger = get_logger(__name__)


class PDFStorage:
    """
    Unified storage for all PDF files with deduplication.

    Features:
    - Consistent storage location for all PDFs
    - Content-based deduplication using SHA256 hashes
    - Organized subdirectories for different sources
    - Metadata tracking for stored files
    """

    def __init__(self, base_path: str = "./data/pdfs"):
        """
        Initialize unified PDF storage.

        Args:
            base_path: Base directory for PDF storage
        """
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

        # Subdirectories for organization
        self.arxiv_dir = self.base_path / "arxiv"
        self.uploads_dir = self.base_path / "uploads"
        self.arxiv_dir.mkdir(exist_ok=True)
        self.uploads_dir.mkdir(exist_ok=True)

        # Hash map file for deduplication
        self.hash_map_file = self.base_path / ".hash_map.json"
        self.hash_map = self._load_hash_map()

        logger.info(f"PDFStorage initialized at: {self.base_path}")

    def compute_file_hash(self, file_path: Path) -> str:
        """
        Compute SHA256 hash of a file for deduplication.

        Args:
            file_path: Path to the file

        Returns:
            SHA256 hash as hex string
        """
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def store_arxiv_pdf(self, source_path: Path, arxiv_id: str) -> Tuple[Path, str, bool]:
        """
        Store an ArXiv PDF with deduplication check.

        Args:
            source_path: Path to the source PDF
            arxiv_id: ArXiv paper ID

        Returns:
            Tuple of (stored_path, file_hash, is_duplicate)
        """
        # Compute hash first
        file_hash = self.compute_file_hash(source_path)

        # Check if already exists by hash
        existing_path = self.find_by_hash(file_hash)
        if existing_path:
            logger.info(f"PDF already exists (duplicate by content): {existing_path}")
            return existing_path, file_hash, True

        # Generate safe filename
        safe_id = re.sub(r'[^\w\-.]', '_', arxiv_id)
        target_path = self.arxiv_dir / f"{safe_id}.pdf"

        # If filename exists with different content, version it
        if target_path.exists():
            existing_hash = self.compute_file_hash(target_path)
            if existing_hash == file_hash:
                logger.info(f"PDF already exists (identical): {target_path}")
                return target_path, file_hash, True
            else:
                # Different content, version the file
                version = 1
                while True:
                    versioned_path = self.arxiv_dir / f"{safe_id}_v{version}.pdf"
                    if not versioned_path.exists():
                        target_path = versioned_path
                        break
                    version += 1
                logger.info(f"Versioning ArXiv PDF: {target_path}")

        # Copy file to storage
        shutil.copy2(source_path, target_path)

        # Update hash map
        self._update_hash_map(file_hash, target_path)

        logger.info(f"Stored ArXiv PDF: {target_path}")
        return target_path, file_hash, False

    def store_uploaded_pdf(self, source_path: Path, original_filename: str) -> Tuple[Path, str, bool]:
        """
        Store an uploaded PDF with deduplication.

        Args:
            source_path: Path to the source PDF
            original_filename: Original filename from upload

        Returns:
            Tuple of (stored_path, file_hash, is_duplicate)
        """
        # Compute hash for deduplication
        file_hash = self.compute_file_hash(source_path)

        # Check if this exact file already exists
        existing_path = self.find_by_hash(file_hash)
        if existing_path:
            logger.info(f"PDF already exists (duplicate): {existing_path}")
            return existing_path, file_hash, True

        # Generate unique filename while preserving original name info
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        safe_name = Path(original_filename).stem[:50]  # Limit length
        safe_name = re.sub(r'[^\w\-.]', '_', safe_name)

        target_path = self.uploads_dir / f"{safe_name}_{timestamp}_{file_hash[:8]}.pdf"

        # Copy file to storage
        shutil.copy2(source_path, target_path)

        # Update hash map
        self._update_hash_map(file_hash, target_path)

        logger.info(f"Stored uploaded PDF: {target_path}")
        return target_path, file_hash, False

    def find_by_hash(self, file_hash: str) -> Optional[Path]:
        """
        Find an existing PDF by its content hash.

        Args:
            file_hash: SHA256 hash to search for

        Returns:
            Path to existing file or None
        """
        if file_hash in self.hash_map:
            path = Path(self.hash_map[file_hash])
            if path.exists():
                return path
            else:
                # Clean up stale entry
                logger.warning(f"Removing stale hash map entry: {file_hash}")
                del self.hash_map[file_hash]
                self._save_hash_map()

        return None

    def get_pdf_info(self, pdf_path: Path) -> Optional[Dict[str, Any]]:
        """
        Get information about a stored PDF.

        Args:
            pdf_path: Path to the PDF file

        Returns:
            Dictionary with file information or None if not found
        """
        if not pdf_path.exists():
            return None

        stats = pdf_path.stat()
        file_hash = self.compute_file_hash(pdf_path)

        # Determine type based on parent directory
        if pdf_path.parent == self.arxiv_dir:
            source_type = "arxiv"
        elif pdf_path.parent == self.uploads_dir:
            source_type = "upload"
        else:
            source_type = "unknown"

        return {
            "path": str(pdf_path),
            "filename": pdf_path.name,
            "size_bytes": stats.st_size,
            "size_mb": round(stats.st_size / (1024 * 1024), 2),
            "created_time": datetime.fromtimestamp(stats.st_ctime).isoformat(),
            "modified_time": datetime.fromtimestamp(stats.st_mtime).isoformat(),
            "hash": file_hash,
            "source_type": source_type
        }

    def _load_hash_map(self) -> Dict[str, str]:
        """Load hash map from disk."""
        if self.hash_map_file.exists():
            try:
                with open(self.hash_map_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading hash map: {e}")
                return {}
        return {}

    def _save_hash_map(self):
        """Save hash map to disk."""
        try:
            with open(self.hash_map_file, 'w') as f:
                json.dump(self.hash_map, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving hash map: {e}")

    def _update_hash_map(self, file_hash: str, file_path: Path):
        """Update hash map with new entry."""
        self.hash_map[file_hash] = str(file_path)
        self._save_hash_map()

    def cleanup_orphaned_entries(self):
        """Remove hash map entries for non-existent files."""
        removed = []
        for file_hash, file_path in list(self.hash_map.items()):
            if not Path(file_path).exists():
                del self.hash_map[file_hash]
                removed.append(file_path)

        if removed:
            self._save_hash_map()
            logger.info(f"Removed {len(removed)} orphaned hash map entries")

        return removed

    def list_all_pdfs(self) -> Dict[str, list]:
        """
        List all stored PDFs organized by type.

        Returns:
            Dictionary with 'arxiv' and 'uploads' lists
        """
        result = {
            "arxiv": [],
            "uploads": []
        }

        # List ArXiv PDFs
        for pdf_path in self.arxiv_dir.glob("*.pdf"):
            info = self.get_pdf_info(pdf_path)
            if info:
                result["arxiv"].append(info)

        # List uploaded PDFs
        for pdf_path in self.uploads_dir.glob("*.pdf"):
            info = self.get_pdf_info(pdf_path)
            if info:
                result["uploads"].append(info)

        return result

    def get_storage_stats(self) -> Dict[str, Any]:
        """
        Get storage statistics.

        Returns:
            Dictionary with storage statistics
        """
        arxiv_files = list(self.arxiv_dir.glob("*.pdf"))
        upload_files = list(self.uploads_dir.glob("*.pdf"))

        arxiv_size = sum(f.stat().st_size for f in arxiv_files)
        upload_size = sum(f.stat().st_size for f in upload_files)
        total_size = arxiv_size + upload_size

        return {
            "arxiv_count": len(arxiv_files),
            "upload_count": len(upload_files),
            "total_count": len(arxiv_files) + len(upload_files),
            "arxiv_size_mb": round(arxiv_size / (1024 * 1024), 2),
            "upload_size_mb": round(upload_size / (1024 * 1024), 2),
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "unique_hashes": len(self.hash_map),
            "storage_path": str(self.base_path)
        }