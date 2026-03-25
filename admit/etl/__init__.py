"""Graduate Admissions ETL Pipeline.

A fail-closed automation system for extracting graduate admissions requirements
from university websites with multi-signal discovery and citation-based validation.

Key Features:
- Multi-signal discovery using lexical, structural, and layout cues
- Fail-closed extraction requiring XPath/PDF citations for every field
- JavaScript rendering with Playwright for dynamic content
- Dual-engine PDF parsing (pdfplumber + pymupdf)
- Business rule validation and hierarchy resolution
- JSON-only output with comprehensive provenance tracking

Example Usage:
    # Discovery phase
    python run_discovery.py --seeds seeds.txt --hierarchical --screenshots

    # Extraction phase
    python run_extract.py --pages out/admissions_pages.jsonl --full-schema

    # Complete pipeline
    ./tools/run_stanford_gsb.sh

Author: Generated with Claude Code
License: MIT
"""

__version__ = "0.1.0"
__author__ = "Graduate Research Tool Team"

# Import main components for convenient access
from .discovery.engine import DiscoveryEngine
from .discovery.classifier import PageClassifier, ClassifiedPage
from .discovery.signals import PageSignals, calculate_page_signals

from .extract.engine import ExtractionEngine
from .extract.schema import RequirementSet, SimpleRequirements
from .extract.llm import LLMClient

from .validation.rules import BusinessRuleValidator
from .validation.inheritance import InheritanceResolver

from .utils.io import read_jsonl, write_jsonl
from .utils.dom import extract_visible_text_segments, TextSegment

__all__ = [
    # Discovery
    "DiscoveryEngine",
    "PageClassifier",
    "ClassifiedPage",
    "PageSignals",
    "calculate_page_signals",
    # Extraction
    "ExtractionEngine",
    "RequirementSet",
    "SimpleRequirements",
    "LLMClient",
    # Validation
    "BusinessRuleValidator",
    "InheritanceResolver",
    # Utilities
    "read_jsonl",
    "write_jsonl",
    "extract_visible_text_segments",
    "TextSegment",
]
