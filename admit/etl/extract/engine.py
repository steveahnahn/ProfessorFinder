"""Main extraction engine for requirements from admissions pages."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Union
from urllib.parse import urlparse

from playwright.async_api import BrowserContext

from ..config import CONFIDENCE_THRESHOLD
from ..utils.io import append_jsonl, ensure_output_dirs, read_jsonl
from ..utils.playwright import navigate_with_retry, new_page
from .html import HTMLSegmenter
from .llm import LLMClient
from .pdf import PDFSegmenter
from .schema import Provenance, RequirementSet, SimpleRequirements, ValidationResult

logger = logging.getLogger(__name__)


class ExtractionEngine:
    """Main engine for extracting requirements from admissions pages."""

    def __init__(self, context: BrowserContext, output_path: str = "out/requirement_sets.jsonl"):
        self.context = context
        self.output_path = output_path
        self.html_segmenter = HTMLSegmenter()
        self.pdf_segmenter = PDFSegmenter()
        self.llm_client = LLMClient()

        # Ensure output directory exists
        ensure_output_dirs("out")

    async def extract_from_pages(
        self,
        pages_jsonl: str,
        use_simple_schema: bool = True,
        max_pages: Optional[int] = None,
    ) -> List[Dict]:
        """
        Extract requirements from discovered admissions pages.

        Args:
            pages_jsonl: Path to admissions pages JSONL file
            use_simple_schema: Whether to use simplified schema for extraction
            max_pages: Maximum number of pages to process (for testing)

        Returns:
            List of extracted requirement sets
        """
        logger.info(f"Starting extraction from {pages_jsonl}")

        # Load discovered pages
        pages = read_jsonl(pages_jsonl)
        if not pages:
            logger.error(f"No pages found in {pages_jsonl}")
            return []

        if max_pages:
            pages = pages[:max_pages]
            logger.info(f"Limited to first {max_pages} pages")

        extracted_sets = []

        for i, page in enumerate(pages, 1):
            url = page.get("url")
            if not url:
                logger.warning(f"Page {i} missing URL, skipping")
                continue

            logger.info(f"Processing page {i}/{len(pages)}: {url}")

            try:
                # Extract requirements from this page
                requirement_set = await self._extract_from_single_page(url, page, use_simple_schema)

                if requirement_set:
                    extracted_sets.append(requirement_set)

                    # Save incrementally
                    await append_jsonl(requirement_set, self.output_path)

                    logger.info(
                        f"Extracted requirements (confidence={requirement_set.get('confidence', 0):.2f}): {url}"
                    )
                else:
                    logger.warning(f"No requirements extracted from: {url}")

            except Exception as e:
                logger.error(f"Error extracting from {url}: {e}")
                continue

        logger.info(
            f"Extraction complete. Processed {len(pages)} pages, extracted {len(extracted_sets)} requirement sets."
        )
        return extracted_sets

    async def _extract_from_single_page(
        self, url: str, page_info: Dict, use_simple_schema: bool
    ) -> Optional[Dict]:
        """Extract requirements from a single page."""

        # Check if URL is a PDF
        if url.lower().endswith(".pdf"):
            return await self._extract_from_pdf_url(url, page_info, use_simple_schema)
        else:
            return await self._extract_from_html_url(url, page_info, use_simple_schema)

    async def _extract_from_html_url(
        self, url: str, page_info: Dict, use_simple_schema: bool
    ) -> Optional[Dict]:
        """Extract requirements from HTML page."""

        async with new_page(self.context) as page:
            # Navigate to page
            if not await navigate_with_retry(page, url):
                logger.error(f"Cannot access URL: {url}")
                return None

            try:
                # Get page content
                html = await page.content()

                # Segment HTML for extraction
                segments = self.html_segmenter.segment_html_for_extraction(html, url)

                if not segments:
                    logger.warning(f"No relevant segments found in {url}")
                    return None

                # Extract with LLM
                schema = SimpleRequirements if use_simple_schema else RequirementSet
                extracted_data = await self.llm_client.extract_requirements(
                    segments=segments,
                    schema=schema,
                    url=url,
                    context=self._build_context_from_page_info(page_info),
                )

                if not extracted_data:
                    return None

                # Calculate confidence
                confidence = self.llm_client.calculate_confidence(extracted_data, segments)

                # Create final requirement set
                if use_simple_schema:
                    # Convert simple schema to full format
                    requirement_set = self._convert_simple_to_full_schema(
                        extracted_data, url, page_info, segments, confidence
                    )
                else:
                    requirement_set = extracted_data
                    requirement_set["confidence"] = confidence

                # Validate
                validation_result = self._validate_requirement_set(requirement_set)
                if not validation_result.is_valid:
                    logger.warning(
                        f"Validation failed for {url}: {validation_result.validation_errors}"
                    )

                return requirement_set

            except Exception as e:
                logger.error(f"Error extracting from HTML {url}: {e}")
                return None

    async def _extract_from_pdf_url(
        self, url: str, page_info: Dict, use_simple_schema: bool
    ) -> Optional[Dict]:
        """Extract requirements from PDF URL."""
        # For PDF URLs, we would need to download the PDF first
        # This is a placeholder implementation
        logger.info(f"PDF extraction not implemented for URL: {url}")
        return None

    def extract_from_pdf_file(
        self, pdf_path: Union[str, Path], url: str = "", use_simple_schema: bool = True
    ) -> Optional[Dict]:
        """Extract requirements from local PDF file."""

        try:
            # Segment PDF for extraction
            segments = self.pdf_segmenter.segment_pdf_for_extraction(pdf_path)

            if not segments:
                logger.warning(f"No relevant segments found in {pdf_path}")
                return None

            # Extract with LLM
            schema = SimpleRequirements if use_simple_schema else RequirementSet

            # Note: This would need to be made async in a full implementation
            # For now, we'll create a basic structure
            logger.info(f"PDF extraction implemented but LLM call needs async context")
            return None

        except Exception as e:
            logger.error(f"Error extracting from PDF {pdf_path}: {e}")
            return None

    def _build_context_from_page_info(self, page_info: Dict) -> str:
        """Build context string from page discovery info."""
        context_parts = []

        institution = page_info.get("institution")
        if institution:
            context_parts.append(f"Institution: {institution}")

        school = page_info.get("school")
        if school:
            context_parts.append(f"School: {school}")

        program_slug = page_info.get("program_slug")
        if program_slug:
            context_parts.append(f"Program: {program_slug}")

        page_type = page_info.get("page_type")
        if page_type:
            context_parts.append(f"Page Type: {page_type}")

        return " | ".join(context_parts)

    def _convert_simple_to_full_schema(
        self, simple_data: Dict, url: str, page_info: Dict, segments: List[Dict], confidence: float
    ) -> Dict:
        """Convert simple schema results to full RequirementSet format."""

        # Build citations list
        citations = []
        for segment in segments[:10]:  # Limit citations
            if segment.get("citation"):
                citation_data = segment["citation"].copy()
                citations.append(
                    {
                        "kind": citation_data.get("kind", "html"),
                        "selector": citation_data.get("selector"),
                        "page": citation_data.get("page"),
                        "line_start": citation_data.get("line_start"),
                        "table": citation_data.get("table"),
                        "snippet": citation_data.get("snippet", "")[:300],
                    }
                )

        # Create full requirement set
        requirement_set = {
            "program_identity": {
                "institution": page_info.get("institution"),
                "school": page_info.get("school"),
                "program_name": simple_data.get("program_name"),
                "degree": simple_data.get("degree_type"),
            },
            "tests": {
                "toefl_min": simple_data.get("toefl_min"),
                "ielts_min": simple_data.get("ielts_min"),
                "gre_status": "required"
                if simple_data.get("gre_required")
                else "not_required"
                if simple_data.get("gre_required") is False
                else None,
                "gmat_status": "required"
                if simple_data.get("gmat_required")
                else "not_required"
                if simple_data.get("gmat_required") is False
                else None,
            },
            "deadlines": [],
            "components": {
                "fee_amount": simple_data.get("application_fee"),
                "letters_count": simple_data.get("letters_of_rec"),
            },
            "provenance": {
                "source_url": url,
                "extraction_date": datetime.now().isoformat(),
                "citations": citations,
            },
            "confidence": confidence,
            "status": "extracted",
        }

        # Add deadline if present
        if simple_data.get("application_deadline"):
            requirement_set["deadlines"].append(
                {
                    "type": "final",
                    "iso_date": simple_data.get("application_deadline"),
                    "audience": "both",
                }
            )

        return requirement_set

    def _validate_requirement_set(self, requirement_set: Dict) -> ValidationResult:
        """Validate a requirement set."""
        errors = []
        warnings = []

        # Basic structure validation
        required_sections = ["program_identity", "tests", "deadlines", "components", "provenance"]
        for section in required_sections:
            if section not in requirement_set:
                errors.append(f"Missing required section: {section}")

        # Confidence validation
        confidence = requirement_set.get("confidence", 0)
        if confidence < 0.3:
            warnings.append(f"Low confidence score: {confidence}")

        # Citation validation
        total_fields = 0
        cited_fields = 0

        def count_citations(obj, path=""):
            nonlocal total_fields, cited_fields
            if isinstance(obj, dict):
                for key, value in obj.items():
                    if (
                        not key.endswith("_citation")
                        and value is not None
                        and value != ""
                        and value != []
                    ):
                        total_fields += 1
                        citation_key = f"{key}_citation"
                        if citation_key in obj:
                            cited_fields += 1

        count_citations(requirement_set)

        citation_coverage = cited_fields / total_fields if total_fields > 0 else 0

        return ValidationResult(
            is_valid=len(errors) == 0,
            confidence_score=confidence,
            validation_errors=errors,
            validation_warnings=warnings,
            total_fields=total_fields,
            cited_fields=cited_fields,
            citation_coverage=citation_coverage,
        )

    def filter_high_confidence_results(self, requirement_sets: List[Dict]) -> List[Dict]:
        """Filter requirement sets to only high-confidence extractions."""
        high_confidence = []

        for req_set in requirement_sets:
            confidence = req_set.get("confidence", 0)
            if confidence >= CONFIDENCE_THRESHOLD:
                high_confidence.append(req_set)

        logger.info(
            f"Filtered to {len(high_confidence)} high-confidence results (threshold={CONFIDENCE_THRESHOLD})"
        )
        return high_confidence

    def get_extraction_summary(self, requirement_sets: List[Dict]) -> Dict:
        """Generate summary statistics for extractions."""
        if not requirement_sets:
            return {"total": 0}

        total = len(requirement_sets)
        confidences = [rs.get("confidence", 0) for rs in requirement_sets]

        # Count successful extractions by field
        field_counts = {
            "toefl_min": 0,
            "ielts_min": 0,
            "gre_required": 0,
            "application_fee": 0,
            "deadlines": 0,
        }

        for rs in requirement_sets:
            tests = rs.get("tests", {})
            components = rs.get("components", {})
            deadlines = rs.get("deadlines", [])

            if tests.get("toefl_min"):
                field_counts["toefl_min"] += 1
            if tests.get("ielts_min"):
                field_counts["ielts_min"] += 1
            if tests.get("gre_status") in ["required", "not_required"]:
                field_counts["gre_required"] += 1
            if components.get("fee_amount"):
                field_counts["application_fee"] += 1
            if deadlines:
                field_counts["deadlines"] += 1

        return {
            "total": total,
            "avg_confidence": sum(confidences) / total,
            "min_confidence": min(confidences),
            "max_confidence": max(confidences),
            "high_confidence_count": sum(1 for c in confidences if c >= CONFIDENCE_THRESHOLD),
            "field_extraction_counts": field_counts,
        }
