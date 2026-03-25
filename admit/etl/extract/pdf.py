"""PDF content parsing with dual engines for admissions requirements."""

import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import fitz  # pymupdf
import pdfplumber

from ..config import MAX_PDF_SIZE

logger = logging.getLogger(__name__)


class PDFSegmenter:
    """Dual-engine PDF parser combining pdfplumber and pymupdf."""

    def __init__(self):
        self.admissions_keywords = {
            "admission",
            "admissions",
            "apply",
            "application",
            "requirements",
            "deadline",
            "deadlines",
            "eligibility",
            "prerequisite",
            "prerequisites",
            "toefl",
            "ielts",
            "gre",
            "gmat",
            "english proficiency",
            "language requirement",
            "transcript",
            "gpa",
            "statement",
            "essay",
            "letter of recommendation",
            "application fee",
            "tuition",
            "financial aid",
            "scholarship",
        }

    def segment_pdf_for_extraction(self, pdf_path: Union[str, Path]) -> List[Dict]:
        """
        Extract segments from PDF with dual parsing engines.
        Combines pdfplumber (tables) and pymupdf (text positioning).
        """
        pdf_path = Path(pdf_path)

        if not pdf_path.exists():
            logger.error(f"PDF file not found: {pdf_path}")
            return []

        if pdf_path.stat().st_size > MAX_PDF_SIZE:
            logger.warning(f"PDF too large ({pdf_path.stat().st_size} bytes), skipping: {pdf_path}")
            return []

        segments = []

        try:
            # Use pdfplumber for structured content extraction
            plumber_segments = self._extract_with_pdfplumber(pdf_path)
            segments.extend(plumber_segments)

            # Use pymupdf for detailed positioning and metadata
            mupdf_segments = self._extract_with_pymupdf(pdf_path)
            segments.extend(mupdf_segments)

            # Deduplicate and merge segments
            segments = self._merge_duplicate_segments(segments)

            # Filter for relevance
            relevant_segments = self._filter_relevant_pdf_segments(segments)

            return relevant_segments

        except Exception as e:
            logger.error(f"Failed to parse PDF {pdf_path}: {e}")
            return []

    def _extract_with_pdfplumber(self, pdf_path: Path) -> List[Dict]:
        """Extract content using pdfplumber (better for tables and layout)."""
        segments = []

        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page_num, page in enumerate(pdf.pages, 1):
                    # Extract text blocks
                    text = page.extract_text()
                    if text:
                        # Split into paragraphs
                        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

                        for para_num, paragraph in enumerate(paragraphs):
                            if len(paragraph) > 10:  # Skip very short paragraphs
                                segments.append(
                                    {
                                        "text": paragraph,
                                        "citation": {
                                            "kind": "pdf",
                                            "page": page_num,
                                            "line_start": para_num + 1,
                                            "snippet": paragraph[:200],
                                        },
                                        "metadata": {"engine": "pdfplumber", "type": "paragraph"},
                                    }
                                )

                    # Extract tables
                    tables = page.extract_tables()
                    for table_num, table in enumerate(tables):
                        if table and len(table) > 1:  # Skip empty tables
                            table_data = self._format_table_data(table, page_num, table_num + 1)
                            segments.append(table_data)

        except Exception as e:
            logger.warning(f"pdfplumber extraction failed for {pdf_path}: {e}")

        return segments

    def _extract_with_pymupdf(self, pdf_path: Path) -> List[Dict]:
        """Extract content using pymupdf (better for text positioning and metadata)."""
        segments = []

        try:
            doc = fitz.open(pdf_path)

            for page_num in range(doc.page_count):
                page = doc.load_page(page_num)

                # Extract text blocks with positioning
                blocks = page.get_text("dict")["blocks"]

                for block_num, block in enumerate(blocks):
                    if "lines" not in block:  # Skip image blocks
                        continue

                    block_text = ""
                    line_count = 0

                    for line in block["lines"]:
                        for span in line["spans"]:
                            text = span["text"].strip()
                            if text:
                                block_text += text + " "
                                line_count += 1

                    block_text = block_text.strip()

                    if len(block_text) > 10 and line_count > 0:
                        # Calculate approximate line position
                        bbox = block["bbox"]
                        y_position = bbox[1]  # Top Y coordinate

                        segments.append(
                            {
                                "text": block_text,
                                "citation": {
                                    "kind": "pdf",
                                    "page": page_num + 1,
                                    "line_start": int(y_position / 15),  # Approximate line number
                                    "snippet": block_text[:200],
                                },
                                "metadata": {
                                    "engine": "pymupdf",
                                    "type": "text_block",
                                    "bbox": bbox,
                                    "y_position": y_position,
                                },
                            }
                        )

            doc.close()

        except Exception as e:
            logger.warning(f"pymupdf extraction failed for {pdf_path}: {e}")

        return segments

    def _format_table_data(self, table: List[List], page_num: int, table_num: int) -> Dict:
        """Format table data for extraction."""
        headers = table[0] if table else []
        rows = table[1:] if len(table) > 1 else []

        # Clean headers and rows
        clean_headers = [str(h).strip() if h else "" for h in headers]
        clean_rows = []

        for row in rows:
            clean_row = [str(cell).strip() if cell else "" for cell in row]
            if any(cell for cell in clean_row):  # Skip empty rows
                clean_rows.append(clean_row)

        # Create text representation
        table_text = ""
        if clean_headers:
            table_text += " | ".join(clean_headers) + "\n"

        for row in clean_rows[:10]:  # Limit rows to prevent huge tables
            table_text += " | ".join(row) + "\n"

        return {
            "text": table_text,
            "citation": {
                "kind": "pdf",
                "page": page_num,
                "table": table_num,
                "snippet": table_text[:200],
            },
            "metadata": {
                "engine": "pdfplumber",
                "type": "table",
                "headers": clean_headers,
                "rows": clean_rows,
            },
        }

    def _merge_duplicate_segments(self, segments: List[Dict]) -> List[Dict]:
        """Remove duplicate segments from different engines."""
        unique_segments = []
        seen_content = set()

        for segment in segments:
            text = segment["text"].strip()

            # Create a hash of the text for deduplication
            text_hash = hash(text[:200])  # Use first 200 chars for comparison

            if text_hash not in seen_content and len(text) > 10:
                unique_segments.append(segment)
                seen_content.add(text_hash)

        return unique_segments

    def _filter_relevant_pdf_segments(self, segments: List[Dict]) -> List[Dict]:
        """Filter and score PDF segments for relevance."""
        scored_segments = []

        for segment in segments:
            score = self._score_pdf_segment_relevance(segment)
            if score > 0:
                scored_segments.append((segment, score))

        # Sort by relevance score descending
        scored_segments.sort(key=lambda x: x[1], reverse=True)

        return [segment for segment, score in scored_segments]

    def _score_pdf_segment_relevance(self, segment: Dict) -> float:
        """Score PDF segment relevance for admissions content."""
        text = segment["text"].lower()
        score = 0.0

        # Keyword matching
        keyword_matches = sum(1 for keyword in self.admissions_keywords if keyword in text)
        if keyword_matches > 0:
            score += min(keyword_matches * 0.4, 1.0)

        # Boost for tables (often contain structured requirements)
        if segment["metadata"].get("type") == "table":
            score *= 1.3

        # Boost for content higher up on page (usually more important)
        y_position = segment["metadata"].get("y_position", 500)
        if y_position < 200:  # Top of page
            score += 0.2

        # Penalty for very short or very long segments
        text_length = len(segment["text"])
        if text_length < 20:
            score *= 0.5
        elif text_length > 1000:
            score *= 0.7

        return score

    def extract_tables_from_pdf(self, pdf_path: Union[str, Path]) -> List[Dict]:
        """Extract only tables from PDF with enhanced formatting."""
        pdf_path = Path(pdf_path)
        tables = []

        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page_num, page in enumerate(pdf.pages, 1):
                    page_tables = page.extract_tables()

                    for table_num, table in enumerate(page_tables):
                        if table and len(table) > 1:
                            # Enhanced table processing
                            processed_table = self._process_requirements_table(
                                table, page_num, table_num + 1
                            )
                            if processed_table:
                                tables.append(processed_table)

        except Exception as e:
            logger.warning(f"Table extraction failed for {pdf_path}: {e}")

        return tables

    def _process_requirements_table(
        self, table: List[List], page_num: int, table_num: int
    ) -> Optional[Dict]:
        """Process tables that likely contain admissions requirements."""
        if not table or len(table) < 2:
            return None

        headers = [str(h).strip() if h else "" for h in table[0]]
        rows = []

        # Check if this looks like a requirements table
        header_text = " ".join(headers).lower()
        if not any(
            keyword in header_text
            for keyword in {"test", "score", "requirement", "minimum", "deadline"}
        ):
            return None

        # Process rows
        for row in table[1:]:
            clean_row = [str(cell).strip() if cell else "" for cell in row]
            if any(cell for cell in clean_row):
                rows.append(clean_row)

        if not rows:
            return None

        # Create structured representation
        structured_data = []
        for row in rows:
            row_dict = {}
            for i, header in enumerate(headers):
                if i < len(row) and header:
                    row_dict[header] = row[i]
            if row_dict:
                structured_data.append(row_dict)

        # Create text representation
        table_text = f"Table {table_num} (Page {page_num}):\n"
        table_text += " | ".join(headers) + "\n"
        table_text += "-" * (len(" | ".join(headers))) + "\n"

        for row in rows:
            table_text += " | ".join(row) + "\n"

        return {
            "text": table_text,
            "citation": {
                "kind": "pdf",
                "page": page_num,
                "table": table_num,
                "snippet": table_text[:200],
            },
            "metadata": {
                "type": "requirements_table",
                "headers": headers,
                "structured_data": structured_data,
            },
        }

    def extract_key_value_from_pdf(self, segments: List[Dict]) -> List[Dict]:
        """Extract key-value pairs specifically from PDF content."""
        pairs = []

        for segment in segments:
            text = segment["text"]

            # PDF-specific patterns
            pdf_patterns = [
                # "Test Name: Score" format
                r"(TOEFL|IELTS|GRE|GMAT|Duolingo)\s*[:\-]\s*(\d+)",
                # "Requirement: Detail" format
                r"([A-Z][A-Za-z\s]{3,30}):\s*([^\n]{10,100})",
                # Bullet point requirements
                r"•\s*([A-Za-z\s]{5,30}):\s*([^\n•]{5,100})",
            ]

            for pattern in pdf_patterns:
                import re

                matches = re.finditer(pattern, text, re.IGNORECASE)
                for match in matches:
                    key, value = match.groups()
                    pairs.append(
                        {
                            "key": key.strip(),
                            "value": value.strip(),
                            "citation": segment["citation"],
                            "source_text": text,
                        }
                    )

        return pairs
