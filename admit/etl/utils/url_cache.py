"""URL caching system to save proven URLs for future runs."""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class URLCache:
    """
    Caches proven URLs to avoid re-discovering them in future runs.

    Saves URLs that are:
    - GUARANTEED to contain useful admissions data
    - Part of core layers for deeper discovery
    - Successfully extracted from with high confidence
    """

    def __init__(self, cache_file: str = "storage/url_cache.json"):
        self.cache_file = Path(cache_file)
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        self.cache = self._load_cache()

    def _load_cache(self) -> Dict:
        """Load cache from disk."""
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r") as f:
                    cache = json.load(f)
                logger.info(f"Loaded URL cache with {len(cache.get('urls', {}))} entries")
                return cache
            except Exception as e:
                logger.warning(f"Failed to load URL cache: {e}")

        return {
            "version": "1.0",
            "created": datetime.now().isoformat(),
            "urls": {},
            "institutions": {},
            "stats": {"total_cached": 0, "successful_extractions": 0, "high_confidence_pages": 0},
        }

    def _save_cache(self):
        """Save cache to disk."""
        try:
            self.cache["last_updated"] = datetime.now().isoformat()
            with open(self.cache_file, "w") as f:
                json.dump(self.cache, f, indent=2, ensure_ascii=False)
            logger.debug(f"Saved URL cache to {self.cache_file}")
        except Exception as e:
            logger.error(f"Failed to save URL cache: {e}")

    def add_proven_url(
        self,
        url: str,
        page_type: str,
        confidence: float,
        institution: str = None,
        school: str = None,
        program: str = None,
        extraction_success: bool = False,
        notes: str = "",
    ):
        """
        Add a proven URL to the cache.

        Args:
            url: The proven URL
            page_type: Type of page (admissions, program, directory, etc.)
            confidence: Discovery/extraction confidence score
            institution: Institution name
            school: School/college name
            program: Program name
            extraction_success: Whether extraction was successful
            notes: Additional notes about this URL
        """
        parsed = urlparse(url)
        domain = parsed.netloc.lower()

        url_entry = {
            "url": url,
            "page_type": page_type,
            "confidence": confidence,
            "institution": institution,
            "school": school,
            "program": program,
            "extraction_success": extraction_success,
            "notes": notes,
            "first_seen": datetime.now().isoformat(),
            "last_verified": datetime.now().isoformat(),
            "verification_count": 1,
            "domain": domain,
        }

        # Update URLs cache
        if url not in self.cache["urls"]:
            self.cache["stats"]["total_cached"] += 1

        if extraction_success:
            self.cache["stats"]["successful_extractions"] += 1

        if confidence >= 0.8:
            self.cache["stats"]["high_confidence_pages"] += 1

        self.cache["urls"][url] = url_entry

        # Update institution cache
        if institution:
            if institution not in self.cache["institutions"]:
                self.cache["institutions"][institution] = {
                    "domain": domain,
                    "schools": {},
                    "proven_urls": [],
                    "last_crawled": datetime.now().isoformat(),
                }

            inst_entry = self.cache["institutions"][institution]
            if url not in inst_entry["proven_urls"]:
                inst_entry["proven_urls"].append(url)

            # Track schools
            if school:
                if school not in inst_entry["schools"]:
                    inst_entry["schools"][school] = {"programs": [], "proven_urls": []}

                school_entry = inst_entry["schools"][school]
                if url not in school_entry["proven_urls"]:
                    school_entry["proven_urls"].append(url)

                if program and program not in school_entry["programs"]:
                    school_entry["programs"].append(program)

        self._save_cache()
        logger.info(f"Added proven URL to cache: {url} (confidence={confidence:.2f})")

    def get_cached_urls(
        self,
        institution: str = None,
        page_type: str = None,
        min_confidence: float = 0.7,
        extraction_success_only: bool = False,
    ) -> List[Dict]:
        """
        Get cached URLs matching criteria.

        Returns list of URL entries that match the filters.
        """
        results = []

        for url, entry in self.cache["urls"].items():
            # Apply filters
            if institution and entry.get("institution") != institution:
                continue

            if page_type and entry.get("page_type") != page_type:
                continue

            if entry.get("confidence", 0) < min_confidence:
                continue

            if extraction_success_only and not entry.get("extraction_success"):
                continue

            results.append(entry.copy())

        return sorted(results, key=lambda x: x.get("confidence", 0), reverse=True)

    def get_seed_urls_for_institution(self, institution: str) -> List[str]:
        """Get all proven URLs for an institution to use as seeds."""
        if institution not in self.cache["institutions"]:
            return []

        return self.cache["institutions"][institution]["proven_urls"]

    def mark_url_verified(self, url: str):
        """Mark URL as recently verified (still working)."""
        if url in self.cache["urls"]:
            entry = self.cache["urls"][url]
            entry["last_verified"] = datetime.now().isoformat()
            entry["verification_count"] = entry.get("verification_count", 0) + 1
            self._save_cache()

    def is_url_recently_crawled(self, url: str, hours: int = 24) -> bool:
        """Check if URL was crawled recently to avoid duplicate work."""
        if url not in self.cache["urls"]:
            return False

        entry = self.cache["urls"][url]
        last_verified = datetime.fromisoformat(entry["last_verified"])
        return datetime.now() - last_verified < timedelta(hours=hours)

    def get_stale_urls(self, days: int = 365) -> List[str]:
        """Get URLs that haven't been verified in X days (for re-validation)."""
        stale_urls = []
        cutoff = datetime.now() - timedelta(days=days)

        for url, entry in self.cache["urls"].items():
            last_verified = datetime.fromisoformat(entry["last_verified"])
            if last_verified < cutoff:
                stale_urls.append(url)

        return stale_urls

    def get_cache_stats(self) -> Dict:
        """Get cache statistics."""
        stats = self.cache["stats"].copy()

        # Calculate additional stats
        stats["institutions_count"] = len(self.cache["institutions"])
        stats["avg_confidence"] = 0

        if self.cache["urls"]:
            confidences = [entry.get("confidence", 0) for entry in self.cache["urls"].values()]
            stats["avg_confidence"] = sum(confidences) / len(confidences)

        # Page type breakdown
        page_types = {}
        for entry in self.cache["urls"].values():
            page_type = entry.get("page_type", "unknown")
            page_types[page_type] = page_types.get(page_type, 0) + 1
        stats["page_type_breakdown"] = page_types

        return stats

    def export_proven_seeds(self, output_file: str, institution: str = None):
        """Export proven URLs as a seeds file for future runs."""
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        cached_urls = self.get_cached_urls(
            institution=institution,
            min_confidence=0.6,  # All good URLs
            extraction_success_only=False,
        )

        with open(output_path, "w") as f:
            f.write(f"# Proven URLs generated from cache\n")
            f.write(f"# Generated: {datetime.now().isoformat()}\n")
            if institution:
                f.write(f"# Institution: {institution}\n")
            f.write(f"# Total URLs: {len(cached_urls)}\n\n")

            current_institution = None
            for entry in cached_urls:
                # Group by institution
                if entry["institution"] != current_institution:
                    current_institution = entry["institution"]
                    f.write(f"\n# {current_institution}\n")

                f.write(f"{entry['url']}")
                if entry.get("notes"):
                    f.write(f"  # {entry['notes']}")
                f.write("\n")

        logger.info(f"Exported {len(cached_urls)} proven URLs to {output_path}")

    def cleanup_old_entries(self, days: int = 730):  # 2 years
        """Remove very old entries that may be stale."""
        cutoff = datetime.now() - timedelta(days=days)
        removed_count = 0

        urls_to_remove = []
        for url, entry in self.cache["urls"].items():
            last_verified = datetime.fromisoformat(entry["last_verified"])
            if last_verified < cutoff and entry.get("verification_count", 0) <= 1:
                urls_to_remove.append(url)

        for url in urls_to_remove:
            del self.cache["urls"][url]
            removed_count += 1

        if removed_count > 0:
            self.cache["stats"]["total_cached"] -= removed_count
            self._save_cache()
            logger.info(f"Cleaned up {removed_count} old cache entries")

    def merge_from_discovery_results(self, pages_file: str):
        """
        Merge high-quality results from a discovery run into the cache.

        This automatically saves proven URLs from successful discovery runs.
        """
        from .io import read_jsonl

        if not Path(pages_file).exists():
            logger.warning(f"Pages file not found: {pages_file}")
            return

        pages = read_jsonl(pages_file)
        added_count = 0

        for page in pages:
            confidence = page.get("confidence", 0)

            # Only cache high-confidence pages
            if confidence >= 0.8:
                self.add_proven_url(
                    url=page["url"],
                    page_type=page.get("page_type", "unknown"),
                    confidence=confidence,
                    institution=page.get("institution"),
                    school=page.get("school"),
                    program=page.get("program_slug"),
                    extraction_success=False,  # Will be updated later
                    notes=f"Auto-added from discovery (score={page.get('score', 0):.2f})",
                )
                added_count += 1

        logger.info(f"Merged {added_count} high-confidence pages into URL cache")

    def merge_from_extraction_results(self, requirements_file: str):
        """
        Update cache with extraction success results.

        This marks URLs where extraction was successful.
        """
        from .io import read_jsonl

        if not Path(requirements_file).exists():
            logger.warning(f"Requirements file not found: {requirements_file}")
            return

        requirements = read_jsonl(requirements_file)
        updated_count = 0

        for req_set in requirements:
            url = req_set.get("provenance", {}).get("source_url")
            confidence = req_set.get("confidence", 0)

            if url and url in self.cache["urls"]:
                # Update existing entry with extraction success
                entry = self.cache["urls"][url]
                entry["extraction_success"] = True
                entry["extraction_confidence"] = confidence
                entry["last_extracted"] = datetime.now().isoformat()
                updated_count += 1

        if updated_count > 0:
            self.cache["stats"]["successful_extractions"] = sum(
                1 for entry in self.cache["urls"].values() if entry.get("extraction_success")
            )
            self._save_cache()
            logger.info(f"Updated {updated_count} cache entries with extraction results")


# Global cache instance
_global_cache = None


def get_url_cache() -> URLCache:
    """Get global URL cache instance."""
    global _global_cache
    if _global_cache is None:
        _global_cache = URLCache()
    return _global_cache
