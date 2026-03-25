"""Configuration constants for ETL pipeline."""

import os
from typing import Dict, Any

# Browser and crawling configuration
PLAYWRIGHT_HEADLESS = os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() == "true"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

# Rate limiting and politeness
MAX_CONCURRENCY_PER_HOST = int(os.getenv("MAX_CONCURRENCY", "2"))
REQUEST_DELAY_SECONDS = 1.0  # Base delay between requests to same host
RETRY_BACKOFF_FACTOR = 2.0  # Exponential backoff multiplier
MAX_RETRIES = 3

# Timeouts
PAGE_LOAD_TIMEOUT = 30000  # Playwright timeout in ms
HTTP_TIMEOUT = 30.0  # httpx timeout in seconds
EXPAND_TIMEOUT = 5000  # Timeout for expanding elements in ms

# Discovery beam sizes
MAX_CANDIDATES_PER_DIRECTORY = 15  # Keep top N candidates per directory page
MAX_ADMISSIONS_PAGES_PER_PROGRAM = 5  # Max admissions page variants to try

# Content extraction
MAX_HTML_SIZE = 10 * 1024 * 1024  # 10MB limit for HTML pages
MAX_PDF_SIZE = 50 * 1024 * 1024  # 50MB limit for PDF files
MAX_SEGMENTS_PER_PAGE = 200  # Limit segments to prevent memory issues

# LLM configuration
LLM_TEMPERATURE = 0.1  # Low temperature for consistent extraction
LLM_MAX_TOKENS = 4000  # Max tokens per request
LLM_TIMEOUT = 60.0  # LLM request timeout

# Scoring weights for discovery
SCORING_WEIGHTS: Dict[str, float] = {
    "url_tokens": 0.3,  # Weight for URL-based signals
    "anchor_text": 0.2,  # Weight for link text signals
    "heading_match": 0.25,  # Weight for heading content
    "layout_cue": 0.15,  # Weight for layout position
    "site_distance": 0.1,  # Weight for path depth from seed
}

# URL patterns for program identification
URL_PROGRAM_TOKENS = {
    "program",
    "degree",
    "mba",
    "ms",
    "ma",
    "phd",
    "jd",
    "md",
    "msx",
    "mscs",
    "mpp",
    "mph",
    "mfa",
    "meng",
    "mba",
    "llm",
    "masters",
    "doctoral",
    "graduate",
}

# URL patterns for admissions pages
URL_ADMISSIONS_TOKENS = {
    "admission",
    "admissions",
    "apply",
    "requirements",
    "how-to-apply",
    "application",
    "deadlines",
    "eligibility",
}

# Content patterns for admissions classification
ADMISSIONS_HEADING_PATTERNS = {
    "admission",
    "apply",
    "requirements",
    "application",
    "deadlines",
    "eligibility",
    "how to apply",
    "admissions process",
}

ADMISSIONS_BODY_PATTERNS = {
    # Test lexicon
    "toefl",
    "ielts",
    "duolingo",
    "gre",
    "gmat",
    "lsat",
    "mcat",
    # Application platforms
    "slate",
    "applyweb",
    "cas",
    "common app",
    # Action words
    "apply now",
    "submit application",
    "application deadline",
}

# Expandable element patterns
EXPANDABLE_SELECTORS = [
    "details",  # HTML details element
    "button[aria-expanded]",
    "a[aria-expanded]",
    "[data-toggle='collapse']",
    "[class*='accordion']",
    "[class*='collaps']",
]

EXPANDABLE_TEXT_PATTERNS = {
    "admissions",
    "admission",
    "apply",
    "requirements",
    "deadlines",
    "english proficiency",
    "english language",
    "show more",
    "expand",
    "application",
    "read more",
    "view details",
}

# Output paths
OUTPUT_DIR = "out"
ADMISSIONS_PAGES_FILE = f"{OUTPUT_DIR}/admissions_pages.jsonl"
REQUIREMENT_SETS_FILE = f"{OUTPUT_DIR}/requirement_sets.jsonl"
SCREENSHOTS_DIR = f"{OUTPUT_DIR}/screenshots"

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

# Validation rules
CONFIDENCE_THRESHOLD = 0.9  # Threshold for auto-approval
FEE_MIN = 0
FEE_MAX = 500
SCORE_VALIDITY_MONTHS_DEFAULT = 24

# Date parsing
CURRENT_YEAR = 2024
MAX_FUTURE_YEARS = 2  # How many years in the future to accept dates
