"""HTML content segmentation for extraction."""

import re
from typing import Dict, List, Optional, Tuple

from bs4 import BeautifulSoup, NavigableString, Tag

from ..config import MAX_HTML_SIZE, MAX_SEGMENTS_PER_PAGE
from ..utils.dom import TextSegment, clean_text, extract_visible_text_segments


class HTMLSegmenter:
    """Segments HTML content for LLM extraction."""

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

    def segment_html_for_extraction(self, html: str, url: str) -> List[Dict]:
        """
        Segment HTML into focused chunks for LLM extraction.
        Each segment includes text content and citation information.
        """
        if len(html) > MAX_HTML_SIZE:
            html = html[:MAX_HTML_SIZE]

        # Extract structured text segments
        text_segments = extract_visible_text_segments(html, min_length=10)

        # Filter and prioritize segments
        relevant_segments = self._filter_relevant_segments(text_segments)

        # Limit to prevent token overflow
        relevant_segments = relevant_segments[:MAX_SEGMENTS_PER_PAGE]

        # Convert to extraction format
        extraction_segments = []
        for segment in relevant_segments:
            extraction_segments.append(
                {
                    "text": clean_text(segment.text),
                    "citation": {
                        "kind": "html",
                        "selector": segment.xpath,
                        "snippet": segment.text[:200],  # First 200 chars for reference
                    },
                    "metadata": {
                        "tag": segment.tag_name,
                        "is_heading": segment.is_heading,
                        "is_link": segment.is_link,
                        "depth": segment.depth,
                    },
                }
            )

        return extraction_segments

    def _filter_relevant_segments(self, segments: List[TextSegment]) -> List[TextSegment]:
        """Filter and prioritize segments likely to contain admissions info."""
        scored_segments = []

        for segment in segments:
            score = self._score_segment_relevance(segment)
            if score > 0:
                scored_segments.append((segment, score))

        # Sort by relevance score descending
        scored_segments.sort(key=lambda x: x[1], reverse=True)

        return [segment for segment, score in scored_segments]

    def _score_segment_relevance(self, segment: TextSegment) -> float:
        """Score segment relevance for admissions content."""
        text_lower = segment.text.lower()
        score = 0.0

        # Keyword matching
        keyword_matches = 0
        for keyword in self.admissions_keywords:
            if keyword in text_lower:
                keyword_matches += 1

        # Base score from keyword density
        if keyword_matches > 0:
            score += min(keyword_matches * 0.3, 1.0)

        # Boost for headings
        if segment.is_heading:
            score *= 1.5

        # Boost for certain tags
        if segment.tag_name in ["p", "div", "li", "td"]:
            score += 0.1

        # Boost for structured content (tables, lists)
        if any(indicator in segment.xpath.lower() for indicator in ["table", "ul", "ol", "dl"]):
            score += 0.2

        # Penalty for very short or very long text
        text_length = len(segment.text)
        if text_length < 20:
            score *= 0.5
        elif text_length > 1000:
            score *= 0.8

        # Penalty for navigation/footer content
        if any(
            nav_indicator in segment.xpath.lower()
            for nav_indicator in ["nav", "footer", "header", "sidebar"]
        ):
            score *= 0.3

        return score

    def extract_tables(self, html: str) -> List[Dict]:
        """Extract and structure table content with citations."""
        soup = BeautifulSoup(html, "lxml")
        tables = []

        for i, table in enumerate(soup.find_all("table")):
            try:
                table_data = self._parse_table(table)
                if table_data["rows"]:  # Only include non-empty tables
                    table_data["citation"] = {
                        "kind": "html",
                        "selector": f"//table[{i + 1}]",
                        "snippet": table.get_text()[:200],
                    }
                    tables.append(table_data)
            except Exception:
                continue

        return tables

    def _parse_table(self, table: Tag) -> Dict:
        """Parse table into structured format."""
        rows = []
        headers = []

        # Extract headers
        header_row = table.find("tr")
        if header_row:
            headers = [th.get_text(strip=True) for th in header_row.find_all(["th", "td"])]

        # Extract data rows
        for row in table.find_all("tr")[1:]:  # Skip header row
            cells = [td.get_text(strip=True) for td in row.find_all(["td", "th"])]
            if cells and any(cell for cell in cells):  # Skip empty rows
                rows.append(cells)

        return {"headers": headers, "rows": rows, "type": "table"}

    def extract_lists(self, html: str) -> List[Dict]:
        """Extract structured list content with citations."""
        soup = BeautifulSoup(html, "lxml")
        lists = []

        for i, list_elem in enumerate(soup.find_all(["ul", "ol", "dl"])):
            try:
                list_data = self._parse_list(list_elem)
                if list_data["items"]:  # Only include non-empty lists
                    list_data["citation"] = {
                        "kind": "html",
                        "selector": f"//{list_elem.name}[{i + 1}]",
                        "snippet": list_elem.get_text()[:200],
                    }
                    lists.append(list_data)
            except Exception:
                continue

        return lists

    def _parse_list(self, list_elem: Tag) -> Dict:
        """Parse list into structured format."""
        items = []
        list_type = list_elem.name

        if list_type == "dl":  # Definition list
            dt_elements = list_elem.find_all("dt")
            dd_elements = list_elem.find_all("dd")

            for dt, dd in zip(dt_elements, dd_elements):
                items.append(
                    {"term": dt.get_text(strip=True), "definition": dd.get_text(strip=True)}
                )
        else:  # ul or ol
            for li in list_elem.find_all("li", recursive=False):
                item_text = li.get_text(strip=True)
                if item_text:
                    items.append(item_text)

        return {"type": list_type, "items": items}

    def extract_key_value_pairs(self, segments: List[Dict]) -> List[Dict]:
        """Extract key-value pairs from segments (useful for requirements)."""
        pairs = []

        for segment in segments:
            text = segment["text"]
            kv_pairs = self._find_key_value_patterns(text)

            for key, value in kv_pairs:
                pairs.append(
                    {
                        "key": key,
                        "value": value,
                        "citation": segment["citation"],
                        "source_text": text,
                    }
                )

        return pairs

    def _find_key_value_patterns(self, text: str) -> List[Tuple[str, str]]:
        """Find key-value patterns in text."""
        pairs = []

        # Pattern: "Key: Value"
        colon_pattern = r"([A-Z][A-Za-z\s]{2,30}):\s*([^\n\r]{5,100})"
        for match in re.finditer(colon_pattern, text):
            key, value = match.groups()
            pairs.append((key.strip(), value.strip()))

        # Pattern: "Key - Value"
        dash_pattern = r"([A-Z][A-Za-z\s]{2,30})\s*[-–—]\s*([^\n\r]{5,100})"
        for match in re.finditer(dash_pattern, text):
            key, value = match.groups()
            pairs.append((key.strip(), value.strip()))

        # Pattern: Requirements format "Test: Score"
        test_pattern = r"(TOEFL|IELTS|GRE|GMAT|Duolingo)\s*:?\s*([0-9]+)"
        for match in re.finditer(test_pattern, text, re.IGNORECASE):
            test_name, score = match.groups()
            pairs.append((test_name.upper(), score))

        return pairs

    def create_focused_segments(
        self, segments: List[Dict], focus_keywords: List[str]
    ) -> List[Dict]:
        """Create focused segments around specific keywords."""
        focused = []

        for segment in segments:
            text_lower = segment["text"].lower()

            # Check if segment contains focus keywords
            if any(keyword.lower() in text_lower for keyword in focus_keywords):
                # Extract context around keywords
                for keyword in focus_keywords:
                    if keyword.lower() in text_lower:
                        context = self._extract_keyword_context(segment["text"], keyword)
                        if context:
                            focused.append(
                                {
                                    "text": context,
                                    "citation": segment["citation"],
                                    "focus_keyword": keyword,
                                    "metadata": segment.get("metadata", {}),
                                }
                            )
                            break

        return focused

    def _extract_keyword_context(self, text: str, keyword: str, context_size: int = 200) -> str:
        """Extract context around a keyword."""
        keyword_lower = keyword.lower()
        text_lower = text.lower()

        start_pos = text_lower.find(keyword_lower)
        if start_pos == -1:
            return ""

        # Find sentence boundaries
        start_context = max(0, start_pos - context_size)
        end_context = min(len(text), start_pos + len(keyword) + context_size)

        # Try to start/end at word boundaries
        context = text[start_context:end_context]

        # Clean up partial words at boundaries
        words = context.split()
        if len(words) > 1:
            if start_context > 0:
                words = words[1:]  # Remove partial first word
            if end_context < len(text):
                words = words[:-1]  # Remove partial last word

            context = " ".join(words)

        return context.strip()
