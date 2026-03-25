"""Multi-signal scoring for page discovery and classification."""

import re
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse

from ..config import (
    ADMISSIONS_BODY_PATTERNS,
    ADMISSIONS_HEADING_PATTERNS,
    SCORING_WEIGHTS,
    URL_ADMISSIONS_TOKENS,
    URL_PROGRAM_TOKENS,
)
from ..utils.dom import TextSegment


class PageSignals:
    """Represents scoring signals for a page."""

    def __init__(
        self,
        url: str,
        url_tokens: float = 0.0,
        anchor_text: float = 0.0,
        heading_match: float = 0.0,
        layout_cue: float = 0.0,
        site_distance: float = 0.0,
    ):
        self.url = url
        self.url_tokens = url_tokens
        self.anchor_text = anchor_text
        self.heading_match = heading_match
        self.layout_cue = layout_cue
        self.site_distance = site_distance

    @property
    def total_score(self) -> float:
        """Calculate weighted total score."""
        return (
            self.url_tokens * SCORING_WEIGHTS["url_tokens"]
            + self.anchor_text * SCORING_WEIGHTS["anchor_text"]
            + self.heading_match * SCORING_WEIGHTS["heading_match"]
            + self.layout_cue * SCORING_WEIGHTS["layout_cue"]
            + self.site_distance * SCORING_WEIGHTS["site_distance"]
        )

    def to_dict(self) -> Dict[str, float]:
        """Convert to dictionary for JSON serialization."""
        return {
            "url_tokens": self.url_tokens,
            "anchor_text": self.anchor_text,
            "heading_match": self.heading_match,
            "layout_cue": self.layout_cue,
            "site_distance": self.site_distance,
        }


def score_url_tokens(url: str, target_tokens: Set[str] = None) -> float:
    """Score URL based on presence of target tokens."""
    if target_tokens is None:
        target_tokens = URL_ADMISSIONS_TOKENS | URL_PROGRAM_TOKENS

    url_lower = url.lower()
    parsed = urlparse(url_lower)

    # Combine path and query components
    url_parts = parsed.path + "?" + (parsed.query or "")

    # Split on common delimiters
    tokens = re.split(r"[/\-_\+\?\&=\.]", url_parts)
    tokens = [t.strip() for t in tokens if len(t.strip()) > 1]

    if not tokens:
        return 0.0

    # Count matches
    matches = sum(1 for token in tokens if token in target_tokens)

    # Normalize by number of tokens
    score = matches / len(tokens)

    # Boost for multiple matches
    if matches > 1:
        score *= 1.2

    # Cap at 1.0
    return min(score, 1.0)


def score_anchor_text(anchor_text: str, context: str = "") -> float:
    """Score link anchor text for admissions relevance."""
    if not anchor_text:
        return 0.0

    text_lower = anchor_text.lower().strip()
    full_text = (text_lower + " " + context.lower()).strip()

    # Direct matches get high scores
    direct_matches = [
        "admission",
        "admissions",
        "apply",
        "application",
        "requirements",
        "how to apply",
        "deadlines",
        "eligibility",
    ]

    for match in direct_matches:
        if match in text_lower:
            return 0.9

    # Partial matches
    partial_tokens = {"admit", "req", "deadline", "apply", "enroll", "entrance"}

    words = text_lower.split()
    partial_score = 0.0
    for word in words:
        for token in partial_tokens:
            if token in word:
                partial_score += 0.3
                break

    # Check context for additional signals
    context_boost = 0.0
    if context:
        context_tokens = {"program", "degree", "graduate", "student"}
        context_words = context.lower().split()
        for word in context_words:
            if any(token in word for token in context_tokens):
                context_boost += 0.1
                break

    total_score = min(partial_score + context_boost, 1.0)
    return total_score


def score_heading_match(segments: List[TextSegment]) -> float:
    """Score page based on heading content matching admissions patterns."""
    if not segments:
        return 0.0

    heading_segments = [s for s in segments if s.is_heading]
    if not heading_segments:
        return 0.0

    total_score = 0.0
    max_level_bonus = 0.0

    for segment in heading_segments:
        text_lower = segment.text.lower()

        # Direct pattern matches
        for pattern in ADMISSIONS_HEADING_PATTERNS:
            if pattern in text_lower:
                score = 0.8

                # Bonus for higher-level headings (h1, h2 more important)
                if segment.tag_name in ["h1", "h2"]:
                    score *= 1.2
                elif segment.tag_name in ["h3", "h4"]:
                    score *= 1.1

                total_score += score
                max_level_bonus = max(max_level_bonus, score)
                break

    # Normalize and apply max bonus for prominence
    if heading_segments:
        avg_score = total_score / len(heading_segments)
        final_score = min(avg_score + (max_level_bonus * 0.3), 1.0)
        return final_score

    return 0.0


def score_layout_cue(segments: List[TextSegment]) -> float:
    """Score page based on layout position and DOM structure cues."""
    if not segments:
        return 0.0

    score = 0.0

    # Look for admissions content in prominent positions
    early_segments = segments[:10]  # First 10 segments likely prominent

    for segment in early_segments:
        text_lower = segment.text.lower()

        # Check for admissions patterns in early content
        for pattern in ADMISSIONS_BODY_PATTERNS:
            if pattern in text_lower:
                position_bonus = 1.0 - (segments.index(segment) / len(segments))
                score += 0.5 * position_bonus
                break

    # Look for navigation/menu structure
    nav_segments = [s for s in segments if "nav" in s.xpath.lower() or "menu" in s.xpath.lower()]
    for segment in nav_segments:
        text_lower = segment.text.lower()
        for pattern in ADMISSIONS_HEADING_PATTERNS:
            if pattern in text_lower:
                score += 0.3
                break

    return min(score, 1.0)


def score_site_distance(url: str, seed_url: str) -> float:
    """Score based on site distance from seed URL."""
    seed_parsed = urlparse(seed_url)
    url_parsed = urlparse(url)

    # Different domain gets 0
    if seed_parsed.netloc != url_parsed.netloc:
        return 0.0

    seed_path_parts = [p for p in seed_parsed.path.split("/") if p]
    url_path_parts = [p for p in url_parsed.path.split("/") if p]

    # Root path gets max score
    if not url_path_parts:
        return 1.0

    # Calculate path distance
    if not seed_path_parts:
        # Seed is root, score based on depth
        depth = len(url_path_parts)
        return max(0.0, 1.0 - (depth * 0.2))

    # Find common prefix length
    common_length = 0
    for i, (seed_part, url_part) in enumerate(zip(seed_path_parts, url_path_parts)):
        if seed_part == url_part:
            common_length += 1
        else:
            break

    # Score based on how much path differs
    seed_remaining = len(seed_path_parts) - common_length
    url_remaining = len(url_path_parts) - common_length

    distance = abs(seed_remaining - url_remaining) + url_remaining
    score = max(0.0, 1.0 - (distance * 0.15))

    return score


def calculate_page_signals(
    url: str,
    anchor_text: str = "",
    anchor_context: str = "",
    segments: List[TextSegment] = None,
    seed_url: str = "",
) -> PageSignals:
    """Calculate all signals for a page."""

    return PageSignals(
        url=url,
        url_tokens=score_url_tokens(url),
        anchor_text=score_anchor_text(anchor_text, anchor_context),
        heading_match=score_heading_match(segments or []),
        layout_cue=score_layout_cue(segments or []),
        site_distance=score_site_distance(url, seed_url) if seed_url else 0.5,
    )


def is_program_page(url: str, segments: List[TextSegment] = None) -> bool:
    """Quick check if URL/content suggests a program page."""
    url_lower = url.lower()

    # URL-based program detection
    for token in URL_PROGRAM_TOKENS:
        if token in url_lower:
            return True

    # Content-based program detection
    if segments:
        program_indicators = {
            "degree",
            "program",
            "major",
            "concentration",
            "track",
            "master",
            "bachelor",
            "doctoral",
            "phd",
            "mba",
            "ms",
            "ma",
        }

        for segment in segments[:20]:  # Check early content
            text_lower = segment.text.lower()
            if any(indicator in text_lower for indicator in program_indicators):
                return True

    return False


def is_admissions_page(url: str, segments: List[TextSegment] = None) -> bool:
    """Quick check if URL/content suggests an admissions page."""
    url_lower = url.lower()

    # URL-based admissions detection
    for token in URL_ADMISSIONS_TOKENS:
        if token in url_lower:
            return True

    # Content-based admissions detection
    if segments:
        for segment in segments[:30]:  # Check early content
            text_lower = segment.text.lower()

            # Check against heading patterns
            for pattern in ADMISSIONS_HEADING_PATTERNS:
                if pattern in text_lower:
                    return True

            # Check against body patterns
            for pattern in ADMISSIONS_BODY_PATTERNS:
                if pattern in text_lower:
                    return True

    return False
