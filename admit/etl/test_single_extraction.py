#!/usr/bin/env python3
"""
Test single URL extraction to debug OpenAI responses
"""

import asyncio
import logging
from extractor.multi_llm_extractor import MultiLLMExtractor

# Enable debug logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

async def test_single_stanford_page():
    """Test extraction from a single Stanford page"""

    print("🧪 TESTING SINGLE PAGE EXTRACTION")
    print("=" * 50)

    # Sample HTML content with clear requirements
    sample_html = """
    <html>
    <head><title>Graduate Admissions - Stanford</title></head>
    <body>
        <h1>Graduate Admission Requirements</h1>
        <div class="requirements">
            <h2>Test Score Requirements</h2>
            <ul>
                <li>TOEFL: Minimum score of 100 (iBT)</li>
                <li>IELTS: Minimum score of 7.0</li>
                <li>GRE: Required for all applicants</li>
                <li>GMAT: Not required</li>
            </ul>

            <h2>Application Components</h2>
            <ul>
                <li>Three letters of recommendation required</li>
                <li>Statement of Purpose required</li>
                <li>Application fee: $125</li>
                <li>Minimum GPA: 3.0</li>
            </ul>

            <h2>Deadlines</h2>
            <p>Application deadline: December 15, 2024</p>
            <p>Priority deadline: November 30, 2024</p>
        </div>
    </body>
    </html>
    """

    extractor = MultiLLMExtractor()

    program_info = {
        "institution": "Stanford University",
        "program_name": "Graduate Programs",
        "degree": "Graduate"
    }

    result = await extractor.extract_requirements(
        url="https://gradadmissions.stanford.edu/test",
        html_content=sample_html,
        program_info=program_info,
        use_fallback=True
    )

    print(f"\n📊 EXTRACTION RESULT:")
    print(f"  Success: {result.success}")
    print(f"  Method: {result.method.value}")
    print(f"  Provider: {result.provider}")
    print(f"  Confidence: {result.confidence}")
    print(f"  Cost: ${result.cost_estimate:.4f}")

    if result.error_message:
        print(f"  Error: {result.error_message}")

    if result.extracted_data:
        print(f"\n📋 EXTRACTED DATA:")
        import json
        print(json.dumps(result.extracted_data, indent=2))
    else:
        print(f"  No structured data extracted")

    if result.raw_response:
        print(f"\n🔍 RAW LLM RESPONSE (first 1000 chars):")
        print(result.raw_response[:1000])

if __name__ == "__main__":
    asyncio.run(test_single_stanford_page())