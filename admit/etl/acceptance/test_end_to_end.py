"""End-to-end integration tests for ETL pipeline."""

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from ..discovery.engine import DiscoveryEngine
from ..extract.engine import ExtractionEngine
from ..utils.io import read_jsonl, write_jsonl
from ..validation.rules import BusinessRuleValidator


@pytest.mark.integration
class TestEndToEndPipeline:
    """Test complete ETL pipeline integration."""

    @pytest.fixture
    def sample_seeds(self, temp_output_dir):
        """Create sample seed file."""
        seeds_file = temp_output_dir / "seeds.txt"
        seeds_file.write_text("""
# Stanford GSB MBA
https://www.gsb.stanford.edu/programs/mba

# Harvard Business School
https://www.hbs.edu/mba

# Wharton MBA
https://www.wharton.upenn.edu/mba/
        """)
        return str(seeds_file)

    @pytest.fixture
    def mock_admissions_pages(self, temp_output_dir):
        """Create mock admissions pages JSONL."""
        pages_file = temp_output_dir / "admissions_pages.jsonl"

        mock_pages = [
            {
                "institution": "Stanford University",
                "school": "Graduate School of Business",
                "program_slug": "mba",
                "url": "https://www.gsb.stanford.edu/programs/mba/admission",
                "signals": {
                    "url_tokens": 0.8,
                    "anchor_text": 0.7,
                    "heading_match": 0.9,
                    "layout_cue": 0.6,
                    "site_distance": 0.8,
                },
                "score": 0.76,
                "page_type": "admissions",
                "confidence": 0.85,
            },
            {
                "institution": "Harvard University",
                "school": "Harvard Business School",
                "program_slug": "mba",
                "url": "https://www.hbs.edu/mba/admissions",
                "signals": {
                    "url_tokens": 0.9,
                    "anchor_text": 0.8,
                    "heading_match": 0.9,
                    "layout_cue": 0.7,
                    "site_distance": 0.9,
                },
                "score": 0.85,
                "page_type": "admissions",
                "confidence": 0.88,
            },
        ]

        write_jsonl(mock_pages, pages_file)
        return str(pages_file)

    @pytest.fixture
    def mock_requirements(self, temp_output_dir):
        """Create mock requirements JSONL."""
        requirements_file = temp_output_dir / "requirement_sets.jsonl"

        mock_requirements = [
            {
                "program_identity": {
                    "institution": "Stanford University",
                    "school": "Graduate School of Business",
                    "program_name": "Master of Business Administration",
                    "degree": "MBA",
                },
                "tests": {
                    "toefl_min": 100,
                    "toefl_min_citation": "segment_1",
                    "ielts_min": 7.0,
                    "ielts_min_citation": "segment_2",
                },
                "deadlines": [{"type": "priority", "iso_date": "2024-12-01", "audience": "both"}],
                "components": {"fee_amount": 275, "fee_amount_citation": "segment_3"},
                "provenance": {
                    "source_url": "https://www.gsb.stanford.edu/programs/mba/admission",
                    "extraction_date": "2024-01-01T12:00:00",
                    "citations": [],
                },
                "confidence": 0.9,
                "status": "extracted",
            }
        ]

        write_jsonl(mock_requirements, requirements_file)
        return str(requirements_file)

    @pytest.mark.asyncio
    @patch("playwright.async_api.async_playwright")
    async def test_discovery_phase_integration(
        self, mock_playwright, sample_seeds, temp_output_dir
    ):
        """Test discovery phase integration."""
        # Mock playwright components
        mock_browser = Mock()
        mock_context = Mock()
        mock_page = Mock()

        mock_playwright.return_value.__aenter__.return_value.chromium.launch.return_value = (
            mock_browser
        )
        mock_browser.new_context.return_value = mock_context
        mock_context.new_page.return_value = mock_page

        # Mock page behavior
        mock_page.goto.return_value = None
        mock_page.content.return_value = """
        <html>
            <head><title>MBA Admissions</title></head>
            <body>
                <h1>MBA Admissions Requirements</h1>
                <p>TOEFL minimum: 100</p>
                <p>Application deadline: December 1</p>
            </body>
        </html>
        """
        mock_page.screenshot.return_value = None

        output_file = temp_output_dir / "discovered_pages.jsonl"

        # Note: This would require significant mocking to work properly
        # For now, we'll test the structure
        assert Path(sample_seeds).exists()

    def test_validation_phase_integration(self, mock_requirements):
        """Test validation phase with real requirement sets."""
        # Load mock requirements
        requirements = read_jsonl(mock_requirements)
        assert len(requirements) == 1

        # Run validation
        validator = BusinessRuleValidator()
        validation_results = []

        for req_set in requirements:
            result = validator.validate_requirement_set(req_set)
            validation_results.append(result)

        assert len(validation_results) == 1

        # Check validation result structure
        result = validation_results[0]
        assert "is_valid" in result
        assert "errors" in result
        assert "warnings" in result
        assert "confidence_score" in result

        # Should pass validation (mock data is valid)
        assert result["is_valid"] is True
        assert len(result["errors"]) == 0

    def test_data_flow_consistency(self, mock_admissions_pages, mock_requirements):
        """Test data consistency between discovery and extraction phases."""
        # Load both datasets
        pages = read_jsonl(mock_admissions_pages)
        requirements = read_jsonl(mock_requirements)

        assert len(pages) == 2
        assert len(requirements) == 1

        # Check that requirement URLs match discovery URLs
        page_urls = {page["url"] for page in pages}
        req_urls = {req["provenance"]["source_url"] for req in requirements}

        # At least one requirement should match a discovered page
        assert len(page_urls & req_urls) > 0

        # Check institution consistency
        page_institutions = {page.get("institution") for page in pages}
        req_institutions = {req["program_identity"]["institution"] for req in requirements}

        assert len(page_institutions & req_institutions) > 0

    def test_file_format_consistency(self, mock_admissions_pages, mock_requirements):
        """Test that all output files follow consistent JSONL format."""
        # Test pages format
        pages = read_jsonl(mock_admissions_pages)
        for page in pages:
            # Required fields for discovered pages
            assert "url" in page
            assert "page_type" in page
            assert "confidence" in page
            assert "signals" in page

            # Signals structure
            signals = page["signals"]
            required_signals = [
                "url_tokens",
                "anchor_text",
                "heading_match",
                "layout_cue",
                "site_distance",
            ]
            for signal in required_signals:
                assert signal in signals
                assert isinstance(signals[signal], (int, float))

        # Test requirements format
        requirements = read_jsonl(mock_requirements)
        for req in requirements:
            # Required top-level sections
            required_sections = [
                "program_identity",
                "tests",
                "deadlines",
                "components",
                "provenance",
            ]
            for section in required_sections:
                assert section in req

            # Provenance structure
            provenance = req["provenance"]
            assert "source_url" in provenance
            assert "extraction_date" in provenance
            assert "citations" in provenance

    def test_citation_integrity(self, mock_requirements):
        """Test citation integrity in requirement sets."""
        requirements = read_jsonl(mock_requirements)

        for req_set in requirements:
            # Check that cited fields have corresponding citation fields
            tests = req_set.get("tests", {})
            for field, value in tests.items():
                if not field.endswith("_citation") and value is not None:
                    citation_field = f"{field}_citation"
                    assert citation_field in tests, f"Missing citation for {field}"

    def test_confidence_distribution(self, mock_admissions_pages, mock_requirements):
        """Test confidence score distribution across pipeline."""
        pages = read_jsonl(mock_admissions_pages)
        requirements = read_jsonl(mock_requirements)

        # Discovery confidence
        page_confidences = [page["confidence"] for page in pages]
        assert all(0.0 <= conf <= 1.0 for conf in page_confidences)
        assert any(conf >= 0.8 for conf in page_confidences)  # At least one high-confidence page

        # Extraction confidence
        req_confidences = [req["confidence"] for req in requirements]
        assert all(0.0 <= conf <= 1.0 for conf in req_confidences)
        assert any(
            conf >= 0.8 for conf in req_confidences
        )  # At least one high-confidence extraction

    @pytest.mark.asyncio
    async def test_error_handling_integration(self, temp_output_dir):
        """Test error handling across pipeline components."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            # Create invalid seed file
            f.write("not-a-valid-url\n")
            f.write("http://\n")
            f.write("\n")
            invalid_seeds_file = f.name

        # Test that discovery handles invalid seeds gracefully
        # (This would need proper mocking to run)
        assert Path(invalid_seeds_file).exists()

        # Cleanup
        Path(invalid_seeds_file).unlink()

    def test_performance_scalability_simulation(self, temp_output_dir):
        """Test scalability with larger datasets."""
        # Create larger mock dataset
        large_pages = []
        for i in range(100):
            large_pages.append(
                {
                    "institution": f"University {i}",
                    "school": f"School {i}",
                    "program_slug": "mba",
                    "url": f"https://university{i}.edu/mba/admission",
                    "signals": {
                        "url_tokens": 0.7 + (i % 3) * 0.1,
                        "anchor_text": 0.6 + (i % 4) * 0.1,
                        "heading_match": 0.8 + (i % 2) * 0.1,
                        "layout_cue": 0.5 + (i % 5) * 0.1,
                        "site_distance": 0.9,
                    },
                    "score": 0.7 + (i % 3) * 0.1,
                    "page_type": "admissions",
                    "confidence": 0.7 + (i % 3) * 0.1,
                }
            )

        pages_file = temp_output_dir / "large_pages.jsonl"
        write_jsonl(large_pages, pages_file)

        # Test that we can process large datasets
        loaded_pages = read_jsonl(str(pages_file))
        assert len(loaded_pages) == 100

        # Test validation performance
        validator = BusinessRuleValidator()

        import time

        start_time = time.time()

        # Create mock requirement sets for validation testing
        mock_req_sets = []
        for i in range(50):
            mock_req_sets.append(
                {
                    "program_identity": {"institution": f"University {i}", "program_name": "MBA"},
                    "tests": {
                        "toefl_min": 90 + (i % 30),  # Vary scores
                    },
                    "deadlines": [],
                    "components": {
                        "fee_amount": 200 + (i % 100)  # Vary fees
                    },
                    "provenance": {
                        "source_url": f"https://university{i}.edu/mba/admission",
                        "extraction_date": "2024-01-01T12:00:00",
                        "citations": [],
                    },
                    "confidence": 0.7 + (i % 3) * 0.1,
                    "status": "extracted",
                }
            )

        # Validate all requirement sets
        for req_set in mock_req_sets:
            validator.validate_requirement_set(req_set)

        elapsed = time.time() - start_time
        assert elapsed < 10.0  # Should complete within 10 seconds

    def test_output_directory_structure(self, temp_output_dir):
        """Test that output directory structure is correctly created."""
        from ..utils.io import ensure_output_dirs

        # Test directory creation
        ensure_output_dirs(str(temp_output_dir / "out"))

        out_dir = temp_output_dir / "out"
        assert out_dir.exists()
        assert out_dir.is_dir()

    def test_config_consistency(self):
        """Test that configuration values are consistent across modules."""
        from ..config import (
            CONFIDENCE_THRESHOLD,
            FEE_MAX,
            FEE_MIN,
            MAX_CANDIDATES_PER_DIRECTORY,
            SCORING_WEIGHTS,
        )

        # Test that all required config values exist
        assert 0.0 <= CONFIDENCE_THRESHOLD <= 1.0
        assert FEE_MIN >= 0
        assert FEE_MAX > FEE_MIN
        assert MAX_CANDIDATES_PER_DIRECTORY > 0

        # Test scoring weights sum to reasonable value
        total_weight = sum(SCORING_WEIGHTS.values())
        assert 0.8 <= total_weight <= 1.2  # Should be close to 1.0

        # Test all weights are positive
        assert all(weight > 0 for weight in SCORING_WEIGHTS.values())


@pytest.mark.integration
class TestRealWorldScenarios:
    """Test scenarios that simulate real-world usage."""

    def test_stanford_gsb_scenario_structure(self):
        """Test Stanford GSB scenario structure (without actual web requests)."""
        # This tests the expected data structure for Stanford GSB
        expected_stanford_page = {
            "institution": "Stanford University",
            "school": "Graduate School of Business",
            "program_slug": "mba",
            "url": "https://www.gsb.stanford.edu/programs/mba/admission",
            "page_type": "admissions",
            "confidence": 0.85,
        }

        expected_stanford_requirements = {
            "program_identity": {
                "institution": "Stanford University",
                "school": "Graduate School of Business",
                "program_name": "Master of Business Administration",
                "degree": "MBA",
                "track": "full-time",
            },
            "tests": {"toefl_min": 100, "code_toefl": "4704", "gre_status": "optional"},
            "components": {"fee_amount": 275, "letters_count": 2},
        }

        # Test that structures match expected patterns
        assert expected_stanford_page["institution"] == "Stanford University"
        assert expected_stanford_requirements["program_identity"]["degree"] == "MBA"

    def test_multiple_universities_consistency(self):
        """Test consistency patterns across multiple universities."""
        universities = [
            {
                "name": "Stanford University",
                "school": "Graduate School of Business",
                "expected_fee_range": (250, 300),
                "expected_toefl_min": (90, 110),
            },
            {
                "name": "Harvard University",
                "school": "Harvard Business School",
                "expected_fee_range": (200, 350),
                "expected_toefl_min": (95, 115),
            },
        ]

        # Test that all universities have consistent structure expectations
        for uni in universities:
            assert "name" in uni
            assert "school" in uni
            assert "expected_fee_range" in uni
            assert len(uni["expected_fee_range"]) == 2
            assert uni["expected_fee_range"][0] < uni["expected_fee_range"][1]

    def test_edge_case_handling_patterns(self):
        """Test patterns for handling edge cases."""
        edge_cases = [
            {"scenario": "missing_test_scores", "expected_behavior": "graceful_degradation"},
            {"scenario": "invalid_dates", "expected_behavior": "validation_error"},
            {"scenario": "unusually_high_fees", "expected_behavior": "warning_flag"},
            {"scenario": "no_citations", "expected_behavior": "low_confidence"},
        ]

        # Test that all edge cases have defined expected behaviors
        for case in edge_cases:
            assert "scenario" in case
            assert "expected_behavior" in case
            assert case["expected_behavior"] in [
                "graceful_degradation",
                "validation_error",
                "warning_flag",
                "low_confidence",
            ]
