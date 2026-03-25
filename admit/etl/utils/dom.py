"""DOM processing utilities for visible text extraction."""

import re
from typing import Dict, List, Optional, Set, Tuple

from bs4 import BeautifulSoup, NavigableString, Tag
from selectolax.parser import HTMLParser


class TextSegment:
    """Represents a text segment with its DOM context."""

    def __init__(
        self,
        text: str,
        xpath: str,
        tag_name: str,
        attributes: Dict[str, str] = None,
        is_heading: bool = False,
        is_link: bool = False,
        depth: int = 0,
    ):
        self.text = text.strip()
        self.xpath = xpath
        self.tag_name = tag_name
        self.attributes = attributes or {}
        self.is_heading = is_heading
        self.is_link = is_link
        self.depth = depth

    def __repr__(self) -> str:
        return (
            f"TextSegment(text='{self.text[:50]}...', xpath='{self.xpath}', tag='{self.tag_name}')"
        )


def extract_visible_text_segments(html: str, min_length: int = 5) -> List[TextSegment]:
    """Extract visible text segments with DOM context using selectolax for speed."""
    parser = HTMLParser(html)

    # Remove script and style elements
    for tag in parser.css("script, style, noscript"):
        tag.decompose()

    segments = []
    _extract_segments_recursive(parser.root, segments, min_length=min_length)

    return segments


def _extract_segments_recursive(
    node,
    segments: List[TextSegment],
    xpath_parts: List[str] = None,
    depth: int = 0,
    min_length: int = 5,
) -> None:
    """Recursively extract text segments from DOM nodes."""
    if xpath_parts is None:
        xpath_parts = []

    if node.tag is None:  # Text node
        text = node.text()
        if text and len(text.strip()) >= min_length:
            xpath = "/" + "/".join(xpath_parts) if xpath_parts else "/text()"
            parent_tag = xpath_parts[-1] if xpath_parts else "text"

            segments.append(
                TextSegment(
                    text=text,
                    xpath=xpath,
                    tag_name=parent_tag,
                    depth=depth,
                )
            )
        return

    tag_name = node.tag
    if not tag_name:
        return

    # Skip invisible elements
    if tag_name.lower() in {"script", "style", "noscript", "meta", "link", "head"}:
        return

    # Check if element is hidden via style
    style = node.attributes.get("style", "")
    if "display:none" in style.replace(" ", "") or "visibility:hidden" in style.replace(" ", ""):
        return

    # Build xpath
    current_xpath = xpath_parts + [tag_name]

    # Get attributes
    attributes = dict(node.attributes) if node.attributes else {}

    # Check if it's a heading or link
    is_heading = tag_name.lower() in {"h1", "h2", "h3", "h4", "h5", "h6"}
    is_link = tag_name.lower() == "a"

    # Extract direct text content
    direct_text = []
    for child in node.iter():
        if child.tag is None:  # Text node
            text = child.text()
            if text:
                direct_text.append(text)

    combined_text = " ".join(direct_text).strip()
    if combined_text and len(combined_text) >= min_length:
        xpath_str = "/" + "/".join(current_xpath)
        segments.append(
            TextSegment(
                text=combined_text,
                xpath=xpath_str,
                tag_name=tag_name,
                attributes=attributes,
                is_heading=is_heading,
                is_link=is_link,
                depth=depth,
            )
        )

    # Process children
    for child in node.iter():
        if child.tag:  # Element node
            _extract_segments_recursive(child, segments, current_xpath, depth + 1, min_length)


def extract_link_context(html: str) -> List[Dict[str, str]]:
    """Extract links with their anchor text and context."""
    soup = BeautifulSoup(html, "lxml")
    links = []

    for link in soup.find_all("a", href=True):
        href = link.get("href", "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue

        anchor_text = link.get_text(strip=True)
        if not anchor_text:
            continue

        # Get surrounding context
        parent = link.parent
        context_text = ""
        if parent:
            # Get text from parent, excluding the link itself
            context_parts = []
            for content in parent.contents:
                if content == link:
                    continue
                if isinstance(content, NavigableString):
                    text = str(content).strip()
                    if text:
                        context_parts.append(text)
                elif isinstance(content, Tag):
                    text = content.get_text(strip=True)
                    if text and content != link:
                        context_parts.append(text)

            context_text = " ".join(context_parts)

        links.append(
            {
                "href": href,
                "anchor_text": anchor_text,
                "context": context_text,
                "tag": link.name,
                "attributes": dict(link.attrs),
            }
        )

    return links


def extract_headings(html: str) -> List[Dict[str, str]]:
    """Extract all headings with hierarchy information."""
    soup = BeautifulSoup(html, "lxml")
    headings = []

    for heading in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        text = heading.get_text(strip=True)
        if not text:
            continue

        level = int(heading.name[1])  # h1 -> 1, h2 -> 2, etc.

        headings.append(
            {
                "text": text,
                "level": level,
                "tag": heading.name,
                "attributes": dict(heading.attrs),
            }
        )

    return headings


def clean_text(text: str) -> str:
    """Clean and normalize text content."""
    if not text:
        return ""

    # Normalize whitespace
    text = re.sub(r"\s+", " ", text)

    # Remove common artifacts
    text = re.sub(r"[\u00a0\u2000-\u200f\u2028-\u202f]", " ", text)  # Various spaces
    text = re.sub(r"[^\w\s\-.,!?;:()\[\]\"'/]", "", text)  # Keep basic punctuation

    return text.strip()


def find_text_by_pattern(segments: List[TextSegment], patterns: Set[str]) -> List[TextSegment]:
    """Find text segments matching any of the given patterns (case-insensitive)."""
    matching_segments = []

    for segment in segments:
        text_lower = segment.text.lower()
        for pattern in patterns:
            if pattern.lower() in text_lower:
                matching_segments.append(segment)
                break

    return matching_segments


def get_xpath_for_element(element: Tag, soup: BeautifulSoup) -> str:
    """Generate XPath for a BeautifulSoup element."""
    path_parts = []
    current = element

    while current and current != soup:
        tag_name = current.name
        if not tag_name:
            break

        # Count preceding siblings of same type
        siblings = current.parent.find_all(tag_name) if current.parent else []
        if len(siblings) > 1:
            index = siblings.index(current) + 1
            path_parts.append(f"{tag_name}[{index}]")
        else:
            path_parts.append(tag_name)

        current = current.parent

    path_parts.reverse()
    return "/" + "/".join(path_parts) if path_parts else "/html"
