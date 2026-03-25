"""Tests for extraction engine and related modules."""

import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pytest

from ..extract.engine import ExtractionEngine
from ..extract.html import HTMLSegmenter
from ..extract.llm import LLMClient, LLMExtractionError
from ..extract.schema import RequirementSet, SimpleRequirements, ValidationResult
from ..validation.rules import BusinessRuleValidator, TestScoreRangeRule


class TestHTMLSegmenter:
    """Test HTML content segmentation."""

    def test_init(self):
        """Test HTML segmenter initialization."""
        segmenter = HTMLSegmenter()
        assert len(segmenter.admissions_keywords) > 0
        assert "admission" in segmenter.admissions_keywords

    def test_segment_html_for_extraction(self, sample_html):
        """Test HTML segmentation for extraction."""
        segmenter = HTMLSegmenter()
        url = "https://example.com/test"

        segments = segmenter.segment_html_for_extraction(sample_html, url)

        assert isinstance(segments, list)
        assert len(segments) > 0

        # Check segment structure
        first_segment = segments[0]
        assert "text" in first_segment
        assert "citation" in first_segment
        assert "metadata" in first_segment

        # Check citation structure
        citation = first_segment["citation"]
        assert citation["kind"] == "html"
        assert "selector" in citation
        assert "snippet" in citation

    def test_extract_tables(self):
        """Test table extraction from HTML."""
        segmenter = HTMLSegmenter()

        html_with_table = """
        <html><body>
            <table>
                <tr><th>Test</th><th>Minimum Score</th></tr>
                <tr><td>TOEFL</td><td>100</td></tr>
                <tr><td>IELTS</td><td>7.0</td></tr>
            </table>
        </body></html>
        """

        tables = segmenter.extract_tables(html_with_table)

        assert len(tables) == 1
        table = tables[0]

        assert "headers" in table
        assert "rows" in table
        assert "citation" in table
        assert len(table["headers"]) == 2
        assert len(table["rows"]) == 2

    def test_extract_lists(self):
        """Test list extraction from HTML."""
        segmenter = HTMLSegmenter()

        html_with_list = """
        <html><body>
            <ul>
                <li>Submit transcripts</li>
                <li>Take TOEFL exam</li>
                <li>Write statement of purpose</li>
            </ul>
        </body></html>
        """

        lists = segmenter.extract_lists(html_with_list)

        assert len(lists) == 1
        list_data = lists[0]

        assert list_data["type"] == "ul"
        assert len(list_data["items"]) == 3
        assert "citation" in list_data

    def test_extract_key_value_pairs(self, sample_extraction_segments):
        """Test key-value pair extraction."""
        segmenter = HTMLSegmenter()

        pairs = segmenter.extract_key_value_pairs(sample_extraction_segments)

        assert isinstance(pairs, list)
        # Should find TOEFL and fee information
        keys_found = [pair["key"] for pair in pairs]
        assert any("TOEFL" in key for key in keys_found)

    def test_filter_relevant_segments(self, sample_text_segments):
        """Test filtering of relevant segments."""
        segmenter = HTMLSegmenter()

        # Should include segments with admissions keywords
        relevant = segmenter._filter_relevant_segments(sample_text_segments)

        assert len(relevant) >= 1  # Should find TOEFL-related segments
        assert all(hasattr(segment, "text") for segment in relevant)


class TestLLMClient:
    """Test LLM client functionality."""

    def test_init_no_api_keys(self):
        """Test initialization when no API keys available."""
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(LLMExtractionError):
                LLMClient()

    @patch("os.environ.get")
    def test_init_with_anthropic_key(self, mock_env_get):
        """Test initialization with Anthropic API key."""

        def mock_get(key, default=None):
            if key == "ANTHROPIC_API_KEY":
                return "test-key"
            return default

        mock_env_get.side_effect = mock_get

        with patch("anthropic.Anthropic"):
            client = LLMClient()
            assert client is not None

    def test_build_extraction_prompt(self, sample_extraction_segments):
        """Test extraction prompt building."""
        with patch("os.environ.get", return_value="test-key"), patch("anthropic.Anthropic"):
            client = LLMClient()

            prompt = client._build_extraction_prompt(
                segments=sample_extraction_segments,
                schema=SimpleRequirements,
                url="https://example.com/test",
                context="Stanford MBA",
            )

            assert isinstance(prompt, str)
            assert "CRITICAL RULES" in prompt
            assert "NEVER generate" in prompt
            assert "https://example.com/test" in prompt
            assert "Stanford MBA" in prompt

    def test_parse_llm_response_valid_json(self):
        """Test parsing valid LLM response."""
        with patch("os.environ.get", return_value="test-key"), patch("anthropic.Anthropic"):
            client = LLMClient()

            response_text = """
            Here is the extracted data:
            {
                "toefl_min": 100,
                "ielts_min": 7.0,
                "application_fee": 275
            }
            """

            result = client._parse_llm_response(response_text, SimpleRequirements)

            assert isinstance(result, dict)
            assert result["toefl_min"] == 100
            assert result["ielts_min"] == 7.0
            assert result["application_fee"] == 275

    def test_parse_llm_response_invalid_json(self):
        """Test parsing invalid LLM response."""
        with patch("os.environ.get", return_value="test-key"), patch("anthropic.Anthropic"):
            client = LLMClient()

            response_text = "This is not JSON at all"

            with pytest.raises(LLMExtractionError):
                client._parse_llm_response(response_text, SimpleRequirements)

    def test_calculate_confidence(self, sample_extraction_segments):
        """Test confidence calculation."""
        with patch("os.environ.get", return_value="test-key"), patch("anthropic.Anthropic"):
            client = LLMClient()

            # Mock extracted data with citations
            extracted_data = {
                "toefl_min": 100,
                "toefl_min_citation": "segment_0",
                "ielts_min": 7.0,
                "ielts_min_citation": "segment_1",
            }

            confidence = client.calculate_confidence(extracted_data, sample_extraction_segments)

            assert 0.0 <= confidence <= 1.0
            assert confidence > 0.5  # Should be decent with citations


class TestExtractionEngine:
    """Test extraction engine functionality."""

    @pytest.fixture
    def mock_extraction_engine(self, mock_browser_context, temp_output_dir):
        """Create extraction engine with mocked dependencies."""
        output_path = temp_output_dir / "test_requirements.jsonl"
        engine = ExtractionEngine(mock_browser_context, str(output_path))

        # Mock LLM client
        engine.llm_client = Mock()
        engine.llm_client.extract_requirements = AsyncMock(
            return_value={"toefl_min": 100, "ielts_min": 7.0, "application_fee": 275}
        )
        engine.llm_client.calculate_confidence = Mock(return_value=0.85)

        return engine

    def test_init(self, mock_extraction_engine):
        """Test extraction engine initialization."""
        assert mock_extraction_engine.context is not None
        assert mock_extraction_engine.html_segmenter is not None
        assert mock_extraction_engine.llm_client is not None

    def test_build_context_from_page_info(self, mock_extraction_engine):
        """Test context building from page info."""
        page_info = {
            "institution": "Stanford University",
            "school": "Graduate School of Business",
            "program_slug": "mba",
            "page_type": "admissions",
        }

        context = mock_extraction_engine._build_context_from_page_info(page_info)

        assert "Stanford University" in context
        assert "Graduate School of Business" in context
        assert "mba" in context
        assert "admissions" in context

    def test_convert_simple_to_full_schema(
        self, mock_extraction_engine, sample_extraction_segments
    ):
        """Test conversion from simple to full schema."""
        simple_data = {
            "toefl_min": 100,
            "ielts_min": 7.0,
            "gre_required": True,
            "application_fee": 275,
            "program_name": "MBA",
            "degree_type": "Master of Business Administration",
        }

        page_info = {"institution": "Stanford University", "school": "Graduate School of Business"}

        full_schema = mock_extraction_engine._convert_simple_to_full_schema(
            simple_data=simple_data,
            url="https://example.com/test",
            page_info=page_info,
            segments=sample_extraction_segments,
            confidence=0.85,
        )

        assert "program_identity" in full_schema
        assert "tests" in full_schema
        assert "components" in full_schema
        assert "provenance" in full_schema

        assert full_schema["tests"]["toefl_min"] == 100
        assert full_schema["tests"]["ielts_min"] == 7.0
        assert full_schema["components"]["fee_amount"] == 275

    def test_validate_requirement_set_valid(self, mock_extraction_engine, sample_requirement_set):
        """Test validation of valid requirement set."""
        result = mock_extraction_engine._validate_requirement_set(sample_requirement_set)

        assert isinstance(result, ValidationResult)
        assert result.is_valid is True
        assert result.confidence_score > 0.5
        assert len(result.validation_errors) == 0

    def test_validate_requirement_set_invalid(
        self, mock_extraction_engine, invalid_requirement_set
    ):
        """Test validation of invalid requirement set."""
        result = mock_extraction_engine._validate_requirement_set(invalid_requirement_set)

        assert isinstance(result, ValidationResult)
        assert result.is_valid is False
        assert len(result.validation_errors) > 0

    def test_get_extraction_summary_empty(self, mock_extraction_engine):
        """Test extraction summary with no data."""
        summary = mock_extraction_engine.get_extraction_summary([])

        assert summary["total"] == 0

    def test_get_extraction_summary_with_data(self, mock_extraction_engine, sample_requirement_set):
        """Test extraction summary with data."""
        requirement_sets = [sample_requirement_set]

        summary = mock_extraction_engine.get_extraction_summary(requirement_sets)

        assert summary["total"] == 1
        assert "avg_confidence" in summary
        assert "field_extraction_counts" in summary
        assert summary["avg_confidence"] > 0.5


class TestBusinessRuleValidator:
    """Test business rule validation."""

    def test_init(self):
        """Test validator initialization."""
        validator = BusinessRuleValidator()
        assert len(validator.rules) > 0

    def test_validate_requirement_set_valid(self, sample_requirement_set):
        """Test validation of valid requirement set."""
        validator = BusinessRuleValidator()

        result = validator.validate_requirement_set(sample_requirement_set)

        assert isinstance(result, dict)
        assert "is_valid" in result
        assert "errors" in result
        assert "warnings" in result

    def test_validate_requirement_set_invalid(self, invalid_requirement_set):
        """Test validation of invalid requirement set."""
        validator = BusinessRuleValidator()

        result = validator.validate_requirement_set(invalid_requirement_set)

        assert result["is_valid"] is False
        assert len(result["errors"]) > 0

    def test_test_score_range_rule(self):
        """Test specific test score range validation rule."""
        rule = TestScoreRangeRule()

        # Valid scores
        valid_req_set = {"tests": {"toefl_min": 100, "ielts_min": 7.0, "gmat_min": 650}}

        issues = rule.validate(valid_req_set)
        assert len(issues) == 0

        # Invalid scores
        invalid_req_set = {
            "tests": {
                "toefl_min": 150,  # Too high
                "ielts_min": -1.0,  # Too low
                "gmat_min": 1000,  # Too high
            }
        }

        issues = rule.validate(invalid_req_set)
        assert len(issues) == 3  # Three validation errors

    def test_get_validation_report_empty(self):
        """Test validation report with empty data."""
        validator = BusinessRuleValidator()

        report = validator.get_validation_report([])

        assert report["total_sets"] == 0

    def test_get_validation_report_with_data(self, sample_requirement_set, invalid_requirement_set):
        """Test validation report with mixed data."""
        validator = BusinessRuleValidator()

        requirement_sets = [sample_requirement_set, invalid_requirement_set]
        report = validator.get_validation_report(requirement_sets)

        assert report["total_sets"] == 2
        assert "validation_rate" in report
        assert "confidence_distribution" in report


class TestSchemaValidation:
    """Test Pydantic schema validation."""

    def test_simple_requirements_valid(self):
        """Test valid simple requirements."""
        data = {"toefl_min": 100, "ielts_min": 7.0, "application_fee": 275}

        req = SimpleRequirements(**data)
        assert req.toefl_min == 100
        assert req.ielts_min == 7.0
        assert req.application_fee == 275

    def test_simple_requirements_invalid_toefl(self):
        """Test invalid TOEFL score in simple requirements."""
        # Note: The schema validation happens at the Pydantic level
        # Invalid scores would be caught by business rules, not schema
        data = {
            "toefl_min": 150  # Invalid but schema allows it
        }

        req = SimpleRequirements(**data)
        assert req.toefl_min == 150  # Schema doesn't validate ranges

    def test_requirement_set_structure(self, sample_requirement_set):
        """Test full requirement set structure."""
        # This tests that our sample data matches expected structure
        assert "program_identity" in sample_requirement_set
        assert "tests" in sample_requirement_set
        assert "deadlines" in sample_requirement_set
        assert "components" in sample_requirement_set
        assert "provenance" in sample_requirement_set

        # Test nested structure
        identity = sample_requirement_set["program_identity"]
        assert "institution" in identity
        assert "school" in identity

        tests = sample_requirement_set["tests"]
        assert "toefl_min" in tests
        assert "toefl_min_citation" in tests


class TestEdgeCases:
    """Test edge cases and error conditions."""

    def test_empty_html_segmentation(self):
        """Test segmentation of empty HTML."""
        segmenter = HTMLSegmenter()
        segments = segmenter.segment_html_for_extraction("", "https://example.com")

        assert isinstance(segments, list)
        assert len(segments) == 0

    def test_malformed_html_segmentation(self):
        """Test segmentation of malformed HTML."""
        segmenter = HTMLSegmenter()
        malformed_html = "<html><body><p>Test<div>Unclosed tags"

        # Should handle gracefully without crashing
        segments = segmenter.segment_html_for_extraction(malformed_html, "https://example.com")
        assert isinstance(segments, list)

    @pytest.mark.asyncio
    async def test_extraction_with_llm_failure(self, mock_extraction_engine):
        """Test extraction when LLM fails."""
        # Mock LLM failure
        mock_extraction_engine.llm_client.extract_requirements = AsyncMock(return_value=None)

        page_info = {"url": "https://example.com/test"}

        result = await mock_extraction_engine._extract_from_single_page(
            url="https://example.com/test", page_info=page_info, use_simple_schema=True
        )

        assert result is None  # Should handle LLM failure gracefully

    def test_confidence_calculation_edge_cases(self):
        """Test confidence calculation edge cases."""
        with patch("os.environ.get", return_value="test-key"), patch("anthropic.Anthropic"):
            client = LLMClient()

            # Empty data
            confidence = client.calculate_confidence({}, [])
            assert confidence == 0.0

            # Data with no citations
            uncited_data = {"toefl_min": 100, "ielts_min": 7.0}
            confidence = client.calculate_confidence(uncited_data, [])
            assert 0.0 <= confidence <= 1.0


class TestPerformance:
    """Test performance-related aspects."""

    def test_large_html_segmentation_performance(self):
        """Test segmentation performance with large HTML."""
        segmenter = HTMLSegmenter()

        # Create large HTML document
        large_html = "<html><body>"
        for i in range(1000):
            large_html += f"<p>Test paragraph {i} with some content</p>"
        large_html += "</body></html>"

        import time

        start_time = time.time()

        segments = segmenter.segment_html_for_extraction(large_html, "https://example.com")

        elapsed = time.time() - start_time
        assert elapsed < 10.0  # Should complete within 10 seconds
        assert isinstance(segments, list)

    def test_validation_performance_many_rules(self, sample_requirement_set):
        """Test validation performance with multiple rules."""
        validator = BusinessRuleValidator()

        import time

        start_time = time.time()

        # Run validation multiple times
        for _ in range(100):
            validator.validate_requirement_set(sample_requirement_set)

        elapsed = time.time() - start_time
        assert elapsed < 5.0  # Should complete within 5 seconds
