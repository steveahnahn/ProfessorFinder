#!/bin/bash

# Stanford GSB MBA Admissions Requirements Extraction
# Complete end-to-end pipeline demonstration

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ETL_DIR="$(dirname "$SCRIPT_DIR")"
SEEDS_FILE="$SCRIPT_DIR/seeds_stanford_gsb.txt"
OUTPUT_DIR="$ETL_DIR/out"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}Stanford GSB MBA Requirements Extraction${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

# Check prerequisites
echo -e "${YELLOW}Checking prerequisites...${NC}"

# Check Python environment
if ! python3 -c "import sys; assert sys.version_info >= (3, 11)" 2>/dev/null; then
    echo -e "${RED}Error: Python 3.11+ required${NC}"
    exit 1
fi

# Check API keys
if [ -z "$ANTHROPIC_API_KEY" ] && [ -z "$OPENAI_API_KEY" ]; then
    echo -e "${RED}Error: Either ANTHROPIC_API_KEY or OPENAI_API_KEY must be set${NC}"
    echo "Set one of these environment variables:"
    echo "  export ANTHROPIC_API_KEY=your_key_here"
    echo "  export OPENAI_API_KEY=your_key_here"
    exit 1
fi

# Check dependencies
if ! python3 -c "import playwright, anthropic, openai" 2>/dev/null; then
    echo -e "${YELLOW}Installing dependencies...${NC}"
    cd "$ETL_DIR"
    pip install -e .
    playwright install chromium
fi

# Check seeds file
if [ ! -f "$SEEDS_FILE" ]; then
    echo -e "${RED}Error: Seeds file not found: $SEEDS_FILE${NC}"
    exit 1
fi

echo -e "${GREEN}Prerequisites check passed!${NC}"
echo ""

# Create output directory
mkdir -p "$OUTPUT_DIR"
mkdir -p "$OUTPUT_DIR/screenshots"

# Step 1: Discovery
echo -e "${BLUE}Step 1: Running Discovery Phase${NC}"
echo "Discovering admissions pages from Stanford GSB seeds..."
echo "Seeds file: $SEEDS_FILE"
echo "Output: $OUTPUT_DIR/admissions_pages_$TIMESTAMP.jsonl"
echo ""

cd "$ETL_DIR"

PAGES_FILE="$OUTPUT_DIR/admissions_pages_$TIMESTAMP.jsonl"

python3 run_discovery.py \
    --seeds "$SEEDS_FILE" \
    --output "$PAGES_FILE" \
    --hierarchical \
    --screenshots \
    --log-level INFO

if [ ! -f "$PAGES_FILE" ] || [ ! -s "$PAGES_FILE" ]; then
    echo -e "${RED}Error: Discovery phase failed or produced no results${NC}"
    exit 1
fi

# Count discovered pages
PAGE_COUNT=$(wc -l < "$PAGES_FILE")
echo -e "${GREEN}Discovery completed: Found $PAGE_COUNT admissions pages${NC}"
echo ""

# Step 2: Extraction
echo -e "${BLUE}Step 2: Running Extraction Phase${NC}"
echo "Extracting requirements from discovered pages..."
echo "Input: $PAGES_FILE"

REQUIREMENTS_FILE="$OUTPUT_DIR/requirement_sets_$TIMESTAMP.jsonl"

python3 run_extract.py \
    --pages "$PAGES_FILE" \
    --output "$REQUIREMENTS_FILE" \
    --log-level INFO

if [ ! -f "$REQUIREMENTS_FILE" ] || [ ! -s "$REQUIREMENTS_FILE" ]; then
    echo -e "${RED}Error: Extraction phase failed or produced no results${NC}"
    exit 1
fi

# Count extracted requirements
REQ_COUNT=$(wc -l < "$REQUIREMENTS_FILE")
echo -e "${GREEN}Extraction completed: Extracted $REQ_COUNT requirement sets${NC}"
echo ""

# Step 3: Results Summary
echo -e "${BLUE}Step 3: Results Summary${NC}"
echo ""

echo -e "${YELLOW}Files Generated:${NC}"
echo "📄 Admissions Pages: $PAGES_FILE ($PAGE_COUNT pages)"
echo "📋 Requirements: $REQUIREMENTS_FILE ($REQ_COUNT sets)"
echo "📸 Screenshots: $OUTPUT_DIR/screenshots/"
echo ""

echo -e "${YELLOW}Sample Results:${NC}"
echo "First discovered page:"
head -n 1 "$PAGES_FILE" | python3 -m json.tool | head -n 10
echo ""

echo "First extracted requirement set:"
head -n 1 "$REQUIREMENTS_FILE" | python3 -m json.tool | head -n 15
echo ""

# Step 4: Quality Analysis
echo -e "${BLUE}Step 4: Quality Analysis${NC}"

# Analyze confidence scores
echo -e "${YELLOW}Confidence Analysis:${NC}"
python3 -c "
import json
import sys

# Analyze pages
with open('$PAGES_FILE', 'r') as f:
    pages = [json.loads(line) for line in f if line.strip()]

page_confidences = [p.get('confidence', 0) for p in pages]
high_conf_pages = sum(1 for c in page_confidences if c >= 0.8)
avg_page_conf = sum(page_confidences) / len(page_confidences) if page_confidences else 0

print(f'📊 Discovery Quality:')
print(f'   Average confidence: {avg_page_conf:.2f}')
print(f'   High confidence (≥0.8): {high_conf_pages}/{len(pages)} pages')
print()

# Analyze requirements
try:
    with open('$REQUIREMENTS_FILE', 'r') as f:
        requirements = [json.loads(line) for line in f if line.strip()]

    req_confidences = [r.get('confidence', 0) for r in requirements]
    high_conf_reqs = sum(1 for c in req_confidences if c >= 0.8)
    avg_req_conf = sum(req_confidences) / len(req_confidences) if req_confidences else 0

    print(f'📊 Extraction Quality:')
    print(f'   Average confidence: {avg_req_conf:.2f}')
    print(f'   High confidence (≥0.8): {high_conf_reqs}/{len(requirements)} sets')
    print()

    # Field extraction success
    fields = ['toefl_min', 'ielts_min', 'gre_status', 'fee_amount', 'deadlines']
    for field in fields:
        if field == 'deadlines':
            count = sum(1 for r in requirements if r.get('deadlines', []))
        else:
            count = sum(1 for r in requirements if r.get('tests', {}).get(field) is not None or r.get('components', {}).get(field) is not None)
        print(f'   {field}: {count}/{len(requirements)} sets')

except Exception as e:
    print(f'Could not analyze requirements: {e}')
"

echo ""

# Step 5: Next Steps
echo -e "${BLUE}Step 5: Next Steps${NC}"
echo ""

echo -e "${YELLOW}Manual Review Recommended:${NC}"
echo "1. Review high-confidence extractions in $REQUIREMENTS_FILE"
echo "2. Validate test scores and deadlines against source pages"
echo "3. Check screenshots in $OUTPUT_DIR/screenshots/ for accuracy"
echo "4. Run additional validation if needed"
echo ""

echo -e "${YELLOW}Integration Options:${NC}"
echo "• Import JSONL files into database"
echo "• Convert to CSV for spreadsheet analysis"
echo "• Use data for application tracking system"
echo ""

# Step 6: Cleanup Options
echo -e "${BLUE}Cleanup${NC}"
echo "Files are preserved with timestamp for review."
echo "To clean up old runs: rm $OUTPUT_DIR/*_*.jsonl"
echo ""

echo -e "${GREEN}✅ Stanford GSB extraction completed successfully!${NC}"
echo -e "${GREEN}📁 Check $OUTPUT_DIR for all output files${NC}"
echo ""

# Optional: Open results in browser if available
if command -v open &> /dev/null && [ -d "$OUTPUT_DIR/screenshots" ]; then
    read -p "Open screenshots folder? (y/N): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        open "$OUTPUT_DIR/screenshots"
    fi
fi