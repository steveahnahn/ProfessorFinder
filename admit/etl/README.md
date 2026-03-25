# Graduate Admissions ETL

Automation-only ETL system for extracting graduate admissions requirements from university websites.

## Features

- **Fail-closed extraction**: Every field must be cited with XPath/PDF coordinates or omitted
- **Multi-signal discovery**: Uses lexical, structural, link-graph, and layout cues
- **JavaScript rendering**: Playwright-based for dynamic content
- **PDF dual parsing**: pdfplumber + pymupdf for line numbers and tables
- **Track variants**: Handles Full-time/Part-time/Executive/Online tracks
- **Validation & inheritance**: Institution → School → Department → Program → Track

## Installation

```bash
# Install dependencies
pip install -e .

# Install Playwright browsers
playwright install chromium

# Set environment variables
export ANTHROPIC_API_KEY=your_key_here
# OR
export OPENAI_API_KEY=your_key_here
```

## Environment Variables

Required for LLM extraction:
- `ANTHROPIC_API_KEY`: For Anthropic Claude API
- `OPENAI_API_KEY`: For OpenAI API (alternative)

Optional:
- `LOG_LEVEL`: DEBUG, INFO, WARNING, ERROR (default: INFO)
- `PLAYWRIGHT_HEADLESS`: true/false (default: true)
- `MAX_CONCURRENCY`: Max concurrent requests per host (default: 2)

## Usage

### Quick Start (Stanford GSB Example)
```bash
# Set your API key
export ANTHROPIC_API_KEY=your_key_here
# OR
export OPENAI_API_KEY=your_key_here

# Run complete pipeline
./tools/run_stanford_gsb.sh
```

### Step-by-Step Usage

#### 1. Discovery
Extract admissions pages from seed URLs:

```bash
# Basic discovery
python run_discovery.py --seeds tools/seeds_stanford_gsb.txt

# Deep hierarchical discovery with screenshots
python run_discovery.py --seeds tools/seeds_stanford_gsb.txt --hierarchical --screenshots

# Custom output location
python run_discovery.py --seeds seeds.txt -o custom/pages.jsonl --max-depth 4
```

Output: `out/admissions_pages.jsonl`

#### 2. Extraction
Extract requirements from discovered pages:

```bash
# Basic extraction (simplified schema)
python run_extract.py --pages out/admissions_pages.jsonl

# Full schema extraction (more comprehensive)
python run_extract.py --pages out/admissions_pages.jsonl --full-schema

# Test on limited pages
python run_extract.py --pages out/admissions_pages.jsonl --max-pages 5
```

Output: `out/requirement_sets.jsonl`

#### 3. Testing
Run the test suite:

```bash
# Install test dependencies
pip install pytest pytest-asyncio

# Run all tests
pytest etl/tests/

# Run specific test categories
pytest etl/tests/test_discovery.py -v
pytest etl/tests/test_extraction.py -v
pytest etl/acceptance/ -v -m integration
```

## Output Formats

### admissions_pages.jsonl
```json
{
  "institution": "Stanford University",
  "school": "Graduate School of Business",
  "program_slug": "mba",
  "url": "https://www.gsb.stanford.edu/programs/mba/admission",
  "signals": {"url_tokens": 0.8, "heading_match": 0.9, "layout_cue": 0.7},
  "score": 0.85,
  "screenshot_path": "screenshots/gsb_mba.png"
}
```

### requirement_sets.jsonl
```json
{
  "program_identity": {
    "institution": "Stanford University",
    "school": "Graduate School of Business",
    "department": "Business Administration",
    "program_name": "Master of Business Administration",
    "degree": "MBA",
    "track": "Full-time"
  },
  "tests": {
    "toefl_min": 100,
    "code_toefl": "4704",
    "gre_status": "optional"
  },
  "deadlines": [
    {
      "type": "priority",
      "iso_date": "2024-12-01",
      "audience": "both"
    }
  ],
  "components": {
    "fee_amount": 275,
    "letters_count": 2
  },
  "provenance": {
    "source_url": "https://www.gsb.stanford.edu/programs/mba/admission",
    "citations": [
      {
        "kind": "html",
        "selector": "//div[@class='requirements']//p[contains(text(),'TOEFL')]",
        "snippet": "TOEFL minimum score of 100 required for international applicants"
      }
    ]
  },
  "confidence": 0.92,
  "status": "approved"
}
```

## Troubleshooting

### No pages discovered
- Check robots.txt compliance
- Verify seed URLs are accessible
- Enable DEBUG logging: `LOG_LEVEL=DEBUG`

### Low confidence scores
- Missing citations (fail-closed principle)
- Conflicting information on page
- Ambiguous date context

### Playwright issues
- Install browsers: `playwright install`
- Check firewall/proxy settings
- Try headless=false for debugging

### LLM extraction fails
- Verify API keys are set
- Check rate limits/quotas
- Review prompt.md for examples

## Performance Tips

- Use beam size ≤ 15 per directory page
- Respect robots.txt and rate limits
- Enable screenshots only for debugging/verification
- Process in batches for large seed lists
- Use `--hierarchical` for comprehensive discovery
- Use `--max-pages` for testing on subsets
- Monitor confidence scores to tune thresholds

## Best Practices

### Discovery
- Start with official program pages as seeds
- Use hierarchical mode for comprehensive coverage
- Take screenshots for manual verification
- Check robots.txt compliance before crawling

### Extraction
- Verify API keys are properly configured
- Use simplified schema for initial testing
- Review high-confidence extractions first
- Validate unusual values (fees, scores) manually

### Validation
- Check citation completeness for fail-closed compliance
- Validate date ranges and test score ranges
- Review confidence distribution across results
- Use business rules to catch extraction errors

## Architecture

```
discovery/     - Multi-signal page discovery and classification
extract/       - HTML/PDF segmentation and LLM extraction
validation/    - Rules engine and inheritance resolution
utils/         - Playwright, DOM, PDF utilities
tests/         - Unit tests
tools/         - Sample seeds and run scripts
acceptance/    - Integration tests
```