"""Pytest configuration and fixtures for ETL tests."""

import asyncio
import tempfile
from pathlib import Path
from typing import Dict, List
from unittest.mock import Mock

import pytest

from ..discovery.classifier import ClassifiedPage
from ..discovery.signals import PageSignals
from ..utils.dom import TextSegment


@pytest.fixture
def sample_html():
    """Sample HTML content for testing."""
    return """
    <html>
        <head><title>MBA Admissions - Stanford GSB</title></head>
        <body>
            <h1>MBA Program Admissions</h1>
            <div class="requirements">
                <h2>Test Requirements</h2>
                <p>TOEFL minimum score: 100</p>
                <p>IELTS minimum score: 7.0</p>
                <p>GMAT is optional but recommended</p>
            </div>
            <div class="deadlines">
                <h2>Application Deadlines</h2>
                <p>Priority deadline: December 1, 2024</p>
                <p>Final deadline: January 15, 2025</p>
            </div>
            <div class="components">
                <p>Application fee: $275</p>
                <p>Two letters of recommendation required</p>
            </div>
        </body>
    </html>
    """


@pytest.fixture
def sample_text_segments():
    """Sample text segments for testing."""
    return [
        TextSegment(
            text="MBA Program Admissions", xpath="//h1", tag_name="h1", is_heading=True, depth=1
        ),
        TextSegment(
            text="TOEFL minimum score: 100",
            xpath="//div[@class='requirements']/p[1]",
            tag_name="p",
            depth=2,
        ),
        TextSegment(
            text="IELTS minimum score: 7.0",
            xpath="//div[@class='requirements']/p[2]",
            tag_name="p",
            depth=2,
        ),
        TextSegment(
            text="Application fee: $275",
            xpath="//div[@class='components']/p[1]",
            tag_name="p",
            depth=2,
        ),
    ]


@pytest.fixture
def sample_classified_page():
    """Sample classified page for testing."""
    signals = PageSignals(
        url="https://gsb.stanford.edu/programs/mba/admission",
        url_tokens=0.8,
        anchor_text=0.7,
        heading_match=0.9,
        layout_cue=0.6,
        site_distance=0.8,
    )

    return ClassifiedPage(
        url="https://gsb.stanford.edu/programs/mba/admission",
        signals=signals,
        page_type="admissions",
        confidence=0.85,
        program_slug="mba",
        institution="Stanford University",
        school="Graduate School of Business",
    )


@pytest.fixture
def sample_requirement_set():
    """Sample requirement set for testing."""
    return {
        "program_identity": {
            "institution": "Stanford University",
            "school": "Graduate School of Business",
            "program_name": "Master of Business Administration",
            "degree": "MBA",
            "track": "full-time",
        },
        "tests": {
            "toefl_min": 100,
            "toefl_min_citation": "segment_1",
            "ielts_min": 7.0,
            "ielts_min_citation": "segment_2",
            "gre_status": "optional",
            "gre_status_citation": "segment_3",
        },
        "deadlines": [
            {"type": "priority", "iso_date": "2024-12-01", "audience": "both"},
            {"type": "final", "iso_date": "2025-01-15", "audience": "both"},
        ],
        "components": {
            "fee_amount": 275,
            "fee_amount_citation": "segment_4",
            "letters_count": 2,
            "letters_count_citation": "segment_5",
        },
        "provenance": {
            "source_url": "https://gsb.stanford.edu/programs/mba/admission",
            "extraction_date": "2024-01-01T12:00:00",
            "citations": [
                {
                    "kind": "html",
                    "selector": "//div[@class='requirements']/p[1]",
                    "snippet": "TOEFL minimum score: 100",
                },
                {
                    "kind": "html",
                    "selector": "//div[@class='requirements']/p[2]",
                    "snippet": "IELTS minimum score: 7.0",
                },
            ],
        },
        "confidence": 0.9,
        "status": "extracted",
    }


@pytest.fixture
def temp_output_dir():
    """Temporary output directory for testing."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield Path(temp_dir)


@pytest.fixture
def sample_seed_urls():
    """Sample seed URLs for testing."""
    return [
        "https://gsb.stanford.edu/programs/mba",
        "https://www.hbs.edu/mba",
        "https://www.wharton.upenn.edu/mba/",
    ]


@pytest.fixture
def mock_browser_context():
    """Mock browser context for testing."""
    mock_context = Mock()
    mock_page = Mock()

    # Mock page navigation
    mock_page.goto.return_value = True
    mock_page.content.return_value = """
    <html><body>
        <h1>Test Page</h1>
        <p>Test content</p>
    </body></html>
    """
    mock_page.screenshot.return_value = None

    # Mock context manager
    mock_context.__aenter__ = Mock(return_value=mock_page)
    mock_context.__aexit__ = Mock(return_value=None)

    return mock_context


@pytest.fixture
def mock_llm_client():
    """Mock LLM client for testing."""
    mock_client = Mock()

    # Mock successful extraction
    mock_client.extract_requirements.return_value = {
        "toefl_min": 100,
        "ielts_min": 7.0,
        "application_fee": 275,
    }

    mock_client.calculate_confidence.return_value = 0.85

    return mock_client


@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop for the entire test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def sample_extraction_segments():
    """Sample segments formatted for LLM extraction."""
    return [
        {
            "text": "TOEFL minimum score: 100",
            "citation": {
                "kind": "html",
                "selector": '//div[@class="requirements"]/p[1]',
                "snippet": "TOEFL minimum score: 100",
            },
            "metadata": {"tag": "p", "is_heading": False, "is_link": False, "depth": 2},
        },
        {
            "text": "IELTS minimum score: 7.0",
            "citation": {
                "kind": "html",
                "selector": '//div[@class="requirements"]/p[2]',
                "snippet": "IELTS minimum score: 7.0",
            },
            "metadata": {"tag": "p", "is_heading": False, "is_link": False, "depth": 2},
        },
        {
            "text": "Application fee: $275",
            "citation": {
                "kind": "html",
                "selector": '//div[@class="components"]/p[1]',
                "snippet": "Application fee: $275",
            },
            "metadata": {"tag": "p", "is_heading": False, "is_link": False, "depth": 2},
        },
    ]


@pytest.fixture
def invalid_requirement_set():
    """Sample requirement set with validation issues."""
    return {
        "program_identity": {
            "institution": "Unknown University",
            # Missing program_name
        },
        "tests": {
            "toefl_min": 150,  # Invalid score > 120
            "ielts_min": -1.0,  # Invalid negative score
            # Missing citations
        },
        "deadlines": [
            {
                "type": "final",
                "iso_date": "invalid-date",  # Invalid date format
                "audience": "both",
            }
        ],
        "components": {
            "fee_amount": 2000  # Unusually high fee
        },
        "provenance": {
            "source_url": "https://example.com",
            "extraction_date": "2024-01-01T12:00:00",
            "citations": [],
        },
        "confidence": 0.3,  # Low confidence
        "status": "extracted",
    }
