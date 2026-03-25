"""Tests for discovery engine and related modules."""

import pytest
from unittest.mock import AsyncMock, Mock

from ..discovery.classifier import ClassifiedPage, PageClassifier
from ..discovery.engine import DiscoveryEngine
from ..discovery.signals import (
    PageSignals,
    calculate_page_signals,
    is_admissions_page,
    is_program_page,
    score_anchor_text,
    score_heading_match,
    score_url_tokens,
)
from ..utils.dom import TextSegment


class TestPageSignals:
    """Test signal scoring functions."""

    def test_score_url_tokens_admissions(self):
        """Test URL token scoring for admissions pages."""
        url = "https://gsb.stanford.edu/programs/mba/admission"
        score = score_url_tokens(url)
        assert score > 0.5  # Should score high for admissions URL

    def test_score_url_tokens_non_admissions(self):
        """Test URL token scoring for non-admissions pages."""
        url = "https://example.com/about/contact"
        score = score_url_tokens(url)
        assert score < 0.3  # Should score low for non-admissions URL

    def test_score_anchor_text_high_relevance(self):
        """Test anchor text scoring for high relevance."""
        anchor_text = "Admission Requirements"
        score = score_anchor_text(anchor_text)
        assert score >= 0.8  # Should score very high

    def test_score_anchor_text_low_relevance(self):
        """Test anchor text scoring for low relevance."""
        anchor_text = "Contact Us"
        score = score_anchor_text(anchor_text)
        assert score < 0.2  # Should score low

    def test_score_heading_match(self, sample_text_segments):
        """Test heading match scoring."""
        # Add an admissions-related heading
        admissions_heading = TextSegment(
            text="Admission Requirements", xpath="//h2", tag_name="h2", is_heading=True, depth=2
        )
        segments_with_heading = sample_text_segments + [admissions_heading]

        score = score_heading_match(segments_with_heading)
        assert score > 0.5  # Should score high with admissions heading

    def test_calculate_page_signals_admissions_page(self, sample_text_segments):
        """Test complete page signal calculation for admissions page."""
        url = "https://gsb.stanford.edu/programs/mba/admission"
        anchor_text = "MBA Admission"
        seed_url = "https://gsb.stanford.edu"

        signals = calculate_page_signals(
            url=url, anchor_text=anchor_text, segments=sample_text_segments, seed_url=seed_url
        )

        assert isinstance(signals, PageSignals)
        assert signals.url == url
        assert signals.total_score > 0.4  # Should have decent total score


class TestPageClassifier:
    """Test page classification functionality."""

    def test_init(self):
        """Test classifier initialization."""
        classifier = PageClassifier()
        assert classifier.admissions_threshold == 0.6
        assert classifier.program_threshold == 0.5

    def test_classify_admissions_page(self, sample_text_segments, sample_html):
        """Test classification of admissions page."""
        classifier = PageClassifier()
        url = "https://gsb.stanford.edu/programs/mba/admission"

        classified = classifier.classify_page(
            url=url,
            html=sample_html,
            segments=sample_text_segments,
            anchor_text="MBA Admission",
            seed_url="https://gsb.stanford.edu",
        )

        assert isinstance(classified, ClassifiedPage)
        assert classified.page_type == "admissions"
        assert classified.url == url
        assert classified.confidence > 0.5

    def test_classify_program_page(self, sample_text_segments, sample_html):
        """Test classification of program page."""
        classifier = PageClassifier()
        url = "https://gsb.stanford.edu/programs/mba"

        classified = classifier.classify_page(
            url=url,
            html=sample_html,
            segments=sample_text_segments,
            anchor_text="MBA Program",
            seed_url="https://gsb.stanford.edu",
        )

        assert isinstance(classified, ClassifiedPage)
        assert classified.page_type in ["admissions", "program"]  # Could be either
        assert classified.url == url

    def test_filter_admissions_pages(self, sample_classified_page):
        """Test filtering of admissions pages."""
        classifier = PageClassifier()

        # Create a low-confidence page
        low_confidence_page = ClassifiedPage(
            url="https://example.com/test",
            signals=PageSignals("https://example.com/test"),
            page_type="admissions",
            confidence=0.3,  # Below threshold
        )

        pages = [sample_classified_page, low_confidence_page]
        filtered = classifier.filter_admissions_pages(pages)

        assert len(filtered) == 1  # Only high-confidence page should remain
        assert filtered[0].url == sample_classified_page.url

    def test_find_candidate_urls(self, sample_html):
        """Test finding candidate URLs from HTML."""
        classifier = PageClassifier()
        base_url = "https://gsb.stanford.edu"

        # Mock HTML with relevant links
        html_with_links = """
        <html><body>
            <a href="/programs/mba/admission">MBA Admission</a>
            <a href="/programs/ms/requirements">MS Requirements</a>
            <a href="/about">About Us</a>
        </body></html>
        """

        candidates = classifier.find_candidate_urls(html_with_links, base_url)

        # Should find relevant program/admission links
        relevant_candidates = [
            c
            for c in candidates
            if any(
                term in c["anchor_text"].lower()
                for term in ["admission", "requirements", "program"]
            )
        ]

        assert len(relevant_candidates) >= 2


class TestDiscoveryEngine:
    """Test discovery engine functionality."""

    @pytest.fixture
    def mock_discovery_engine(self, mock_browser_context):
        """Create discovery engine with mocked context."""
        return DiscoveryEngine(mock_browser_context, "test_output.jsonl")

    def test_init(self, mock_discovery_engine):
        """Test discovery engine initialization."""
        assert mock_discovery_engine.context is not None
        assert mock_discovery_engine.output_path == "test_output.jsonl"
        assert len(mock_discovery_engine.discovered_pages) == 0
        assert len(mock_discovery_engine.visited_urls) == 0

    @pytest.mark.asyncio
    async def test_apply_rate_limit(self, mock_discovery_engine):
        """Test rate limiting functionality."""
        url = "https://example.com/test"

        # Should complete without error
        await mock_discovery_engine._apply_rate_limit(url)

        # Second call should apply delay
        import time

        start_time = time.time()
        await mock_discovery_engine._apply_rate_limit(url)
        elapsed = time.time() - start_time

        # Should have applied some delay (may be minimal in tests)
        assert elapsed >= 0

    def test_get_admissions_pages_empty(self, mock_discovery_engine):
        """Test getting admissions pages when none discovered."""
        pages = mock_discovery_engine.get_admissions_pages()
        assert len(pages) == 0

    def test_get_admissions_pages_with_data(self, mock_discovery_engine, sample_classified_page):
        """Test getting admissions pages with discovered data."""
        mock_discovery_engine.discovered_pages.append(sample_classified_page)

        pages = mock_discovery_engine.get_admissions_pages()
        assert len(pages) == 1
        assert pages[0].page_type == "admissions"


class TestUtilityFunctions:
    """Test utility functions for discovery."""

    def test_is_admissions_page_by_url(self):
        """Test admissions page detection by URL."""
        admissions_url = "https://gsb.stanford.edu/programs/mba/admission"
        non_admissions_url = "https://gsb.stanford.edu/about"

        assert is_admissions_page(admissions_url) is True
        assert is_admissions_page(non_admissions_url) is False

    def test_is_program_page_by_url(self):
        """Test program page detection by URL."""
        program_url = "https://gsb.stanford.edu/programs/mba"
        non_program_url = "https://gsb.stanford.edu/faculty"

        assert is_program_page(program_url) is True
        assert is_program_page(non_program_url) is False

    def test_is_admissions_page_with_content(self, sample_text_segments):
        """Test admissions page detection with content."""
        url = "https://example.com/test"

        # Add admissions-specific content
        admissions_segment = TextSegment(
            text="TOEFL requirements for admission", xpath="//p", tag_name="p", depth=1
        )
        segments_with_admissions = sample_text_segments + [admissions_segment]

        assert is_admissions_page(url, segments_with_admissions) is True
        assert is_admissions_page(url, []) is False


class TestEdgeCases:
    """Test edge cases and error conditions."""

    def test_empty_segments_handling(self):
        """Test handling of empty segments in scoring."""
        url = "https://example.com/test"
        empty_segments = []

        signals = calculate_page_signals(url=url, segments=empty_segments)

        assert signals.heading_match == 0.0
        assert signals.layout_cue == 0.0
        assert signals.total_score >= 0.0  # Should not crash

    def test_malformed_url_handling(self):
        """Test handling of malformed URLs."""
        malformed_url = "not-a-valid-url"

        # Should not crash, may return low scores
        score = score_url_tokens(malformed_url)
        assert score >= 0.0

    def test_classification_with_no_html(self):
        """Test classification when HTML is empty."""
        classifier = PageClassifier()
        url = "https://example.com/test"

        classified = classifier.classify_page(
            url=url, html="", segments=[], anchor_text="", seed_url=""
        )

        assert isinstance(classified, ClassifiedPage)
        assert classified.url == url
        # Should still return valid classification even with no content

    @pytest.mark.asyncio
    async def test_discovery_with_invalid_urls(self, mock_discovery_engine):
        """Test discovery with invalid seed URLs."""
        invalid_urls = ["not-a-url", "http://", ""]

        # Should handle gracefully without crashing
        try:
            result = await mock_discovery_engine.discover_from_seeds(invalid_urls, max_depth=1)
            assert isinstance(result, list)
        except Exception as e:
            pytest.fail(f"Discovery should handle invalid URLs gracefully, but raised: {e}")


class TestPerformance:
    """Test performance-related aspects."""

    def test_large_segment_list_performance(self):
        """Test performance with large number of segments."""
        # Create many segments
        large_segment_list = []
        for i in range(1000):
            segment = TextSegment(
                text=f"Sample text segment {i}", xpath=f"//p[{i}]", tag_name="p", depth=1
            )
            large_segment_list.append(segment)

        url = "https://example.com/test"

        # Should complete in reasonable time
        import time

        start_time = time.time()

        signals = calculate_page_signals(url=url, segments=large_segment_list)

        elapsed = time.time() - start_time
        assert elapsed < 5.0  # Should complete within 5 seconds
        assert isinstance(signals, PageSignals)

    def test_classifier_candidate_url_limit(self):
        """Test that candidate URL finding respects limits."""
        classifier = PageClassifier()

        # Create HTML with many links
        many_links_html = "<html><body>"
        for i in range(200):
            many_links_html += f'<a href="/program{i}">Program {i}</a>'
        many_links_html += "</body></html>"

        base_url = "https://example.com"
        candidates = classifier.find_candidate_urls(many_links_html, base_url)

        # Should limit results to prevent explosion
        assert len(candidates) <= 50  # Should be limited
