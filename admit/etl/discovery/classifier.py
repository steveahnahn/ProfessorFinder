"""Page classification for admissions content discovery."""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

from ..utils.dom import TextSegment, extract_headings, extract_link_context
from .signals import PageSignals, calculate_page_signals, is_admissions_page, is_program_page

logger = logging.getLogger(__name__)


@dataclass
class ClassifiedPage:
    """Represents a classified page with its signals and metadata."""

    url: str
    signals: PageSignals
    page_type: str  # "admissions", "program", "directory", "other"
    confidence: float
    screenshot_path: Optional[str] = None
    program_slug: Optional[str] = None
    institution: Optional[str] = None
    school: Optional[str] = None

    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "url": self.url,
            "signals": self.signals.to_dict(),
            "page_type": self.page_type,
            "confidence": self.confidence,
            "score": self.signals.total_score,
            "screenshot_path": self.screenshot_path,
            "program_slug": self.program_slug,
            "institution": self.institution,
            "school": self.school,
        }


class PageClassifier:
    """Classifies pages based on content and URL signals."""

    def __init__(self):
        self.admissions_threshold = 0.6
        self.program_threshold = 0.5

    def classify_page(
        self,
        url: str,
        html: str,
        segments: List[TextSegment],
        anchor_text: str = "",
        anchor_context: str = "",
        seed_url: str = "",
        screenshot_path: Optional[str] = None,
    ) -> ClassifiedPage:
        """Classify a single page."""

        # Calculate multi-signal score
        signals = calculate_page_signals(
            url=url,
            anchor_text=anchor_text,
            anchor_context=anchor_context,
            segments=segments,
            seed_url=seed_url,
        )

        # Determine page type and confidence
        page_type, confidence = self._determine_page_type(url, segments, signals)

        # Extract metadata
        program_slug = self._extract_program_slug(url, segments)
        institution, school = self._extract_institution_info(url, segments)

        return ClassifiedPage(
            url=url,
            signals=signals,
            page_type=page_type,
            confidence=confidence,
            screenshot_path=screenshot_path,
            program_slug=program_slug,
            institution=institution,
            school=school,
        )

    def _determine_page_type(
        self,
        url: str,
        segments: List[TextSegment],
        signals: PageSignals,
    ) -> Tuple[str, float]:
        """Determine page type and confidence level."""

        # Quick checks first
        if is_admissions_page(url, segments):
            if signals.total_score >= self.admissions_threshold:
                return "admissions", min(0.9, signals.total_score + 0.1)
            else:
                return "admissions", signals.total_score

        if is_program_page(url, segments):
            if signals.total_score >= self.program_threshold:
                return "program", min(0.8, signals.total_score + 0.1)
            else:
                return "program", signals.total_score

        # Check for directory pages
        if self._is_directory_page(url, segments):
            return "directory", max(0.3, signals.total_score)

        # Default to other
        return "other", signals.total_score

    def _is_directory_page(self, url: str, segments: List[TextSegment]) -> bool:
        """Check if page appears to be a directory/listing page."""
        url_lower = url.lower()

        # URL patterns suggesting directory
        directory_patterns = {
            "programs",
            "degrees",
            "academics",
            "schools",
            "departments",
            "majors",
            "graduate",
            "undergraduate",
            "directory",
            "list",
        }

        for pattern in directory_patterns:
            if pattern in url_lower:
                break
        else:
            return False

        # Content patterns suggesting directory
        if not segments:
            return False

        # Look for multiple links in early content
        links = [s for s in segments[:50] if s.is_link]
        if len(links) < 3:
            return False

        # Check if links contain program-like terms
        program_link_count = 0
        for link in links:
            text_lower = link.text.lower()
            if any(
                term in text_lower
                for term in {"master", "bachelor", "program", "degree", "mba", "ms", "ma", "phd"}
            ):
                program_link_count += 1

        return program_link_count >= 2

    def _extract_program_slug(self, url: str, segments: List[TextSegment]) -> Optional[str]:
        """Extract program slug from URL or content."""
        url_lower = url.lower()
        parsed = urlparse(url_lower)
        path_parts = [p for p in parsed.path.split("/") if p]

        # Common program slugs
        program_slugs = {
            "mba",
            "ms",
            "ma",
            "phd",
            "jd",
            "md",
            "mpp",
            "mph",
            "mfa",
            "meng",
            "mscs",
            "msx",
            "llm",
            "masters",
            "master",
            "doctoral",
            "graduate",
        }

        # Check URL path for program slugs
        for part in path_parts:
            if part in program_slugs:
                return part

        # Check for compound programs
        for part in path_parts:
            for slug in program_slugs:
                if slug in part and len(part) <= 10:  # Reasonable length
                    return part

        # Extract from content if not in URL
        if segments:
            for segment in segments[:20]:  # Early content
                text_lower = segment.text.lower()
                for slug in program_slugs:
                    if slug in text_lower and segment.is_heading:
                        return slug

        return None

    def _extract_institution_info(
        self, url: str, segments: List[TextSegment]
    ) -> Tuple[Optional[str], Optional[str]]:
        """Extract institution and school names."""
        parsed = urlparse(url)
        domain = parsed.netloc.lower()

        # Extract institution from domain
        institution = self._extract_institution_from_domain(domain)

        # Extract school from URL path or content
        school = self._extract_school_from_url_and_content(url, segments)

        return institution, school

    def _extract_institution_from_domain(self, domain: str) -> Optional[str]:
        """Extract institution name from domain."""
        # Remove common prefixes/suffixes
        domain = domain.replace("www.", "").replace(".edu", "").replace(".ac.", "")

        # Common institution patterns
        institution_mappings = {
            "stanford": "Stanford University",
            "harvard": "Harvard University",
            "mit": "Massachusetts Institute of Technology",
            "berkeley": "University of California, Berkeley",
            "ucla": "University of California, Los Angeles",
            "columbia": "Columbia University",
            "yale": "Yale University",
            "princeton": "Princeton University",
            "upenn": "University of Pennsylvania",
            "cornell": "Cornell University",
            "chicago": "University of Chicago",
            "northwestern": "Northwestern University",
            "duke": "Duke University",
            "nyu": "New York University",
            "georgetown": "Georgetown University",
            "cmu": "Carnegie Mellon University",
            "wharton": "University of Pennsylvania (Wharton)",
        }

        for key, name in institution_mappings.items():
            if key in domain:
                return name

        # Generic university extraction
        if "university" in domain or "college" in domain:
            # Try to extract from domain parts
            parts = domain.split(".")
            for part in parts:
                if len(part) > 3 and part not in {"edu", "www", "com"}:
                    return part.title() + " University"

        return None

    def _extract_school_from_url_and_content(
        self, url: str, segments: List[TextSegment]
    ) -> Optional[str]:
        """Extract school name from URL path or page content."""
        url_lower = url.lower()
        parsed = urlparse(url_lower)
        path_parts = [p for p in parsed.path.split("/") if p]

        # School patterns in URL
        school_patterns = {
            "gsb": "Graduate School of Business",
            "business": "School of Business",
            "engineering": "School of Engineering",
            "medicine": "School of Medicine",
            "law": "School of Law",
            "education": "School of Education",
            "arts": "School of Arts and Sciences",
            "public": "School of Public Policy",
            "graduate": "Graduate School",
        }

        for part in path_parts:
            for pattern, school_name in school_patterns.items():
                if pattern in part:
                    return school_name

        # Extract from subdomain
        if "." in parsed.netloc:
            subdomain = parsed.netloc.split(".")[0]
            for pattern, school_name in school_patterns.items():
                if pattern in subdomain:
                    return school_name

        # Extract from early page content
        if segments:
            for segment in segments[:10]:
                if segment.is_heading:
                    text_lower = segment.text.lower()
                    for pattern, school_name in school_patterns.items():
                        if pattern in text_lower and "school" in text_lower:
                            return school_name

        return None

    def filter_admissions_pages(self, pages: List[ClassifiedPage]) -> List[ClassifiedPage]:
        """Filter and rank admissions pages."""
        admissions_pages = [
            p
            for p in pages
            if p.page_type == "admissions" and p.confidence >= self.admissions_threshold
        ]

        # Sort by score descending
        admissions_pages.sort(key=lambda p: p.signals.total_score, reverse=True)

        return admissions_pages

    def find_candidate_urls(self, html: str, base_url: str) -> List[Dict[str, str]]:
        """Find candidate URLs from page links."""
        links = extract_link_context(html)
        candidates = []

        for link in links:
            href = link["href"]
            anchor_text = link["anchor_text"]
            context = link["context"]

            # Resolve relative URLs
            full_url = urljoin(base_url, href)

            # Skip non-HTTP URLs
            if not full_url.startswith(("http://", "https://")):
                continue

            # Basic relevance check
            text_lower = anchor_text.lower()
            relevance_terms = {
                "admission",
                "admissions",
                "apply",
                "application",
                "requirements",
                "program",
                "degree",
                "master",
                "graduate",
                "mba",
                "ms",
                "ma",
                "phd",
            }

            if any(term in text_lower for term in relevance_terms):
                candidates.append(
                    {
                        "url": full_url,
                        "anchor_text": anchor_text,
                        "context": context,
                    }
                )

        return candidates[:50]  # Limit candidates to prevent explosion
