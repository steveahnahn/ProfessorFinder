#!/usr/bin/env python3
"""
Debug what HTML content we're actually sending to OpenAI
"""

import asyncio
import aiohttp
from extractor.multi_llm_extractor import MultiLLMExtractor

async def debug_stanford_html():
    """Debug the HTML extraction process"""

    print("🔍 DEBUGGING STANFORD HTML EXTRACTION")
    print("=" * 50)

    # Test URL - real Stanford graduate admissions
    test_url = "https://gradadmissions.stanford.edu"

    # Fetch the page
    async with aiohttp.ClientSession() as session:
        async with session.get(test_url) as response:
            if response.status == 200:
                raw_html = await response.text()
                print(f"✅ Fetched {len(raw_html)} characters from {test_url}")
            else:
                print(f"❌ Failed to fetch {test_url}: {response.status}")
                return

    # Use the same extraction logic as our LLM extractor
    extractor = MultiLLMExtractor()
    extracted_content = extractor._extract_relevant_segments(raw_html)

    print(f"\n📄 RAW HTML LENGTH: {len(raw_html)} characters")
    print(f"📄 EXTRACTED CONTENT LENGTH: {len(extracted_content)} characters")

    print(f"\n🎯 FIRST 1000 CHARS OF EXTRACTED CONTENT:")
    print("-" * 50)
    print(extracted_content[:1000])
    print("-" * 50)

    print(f"\n🔍 CONTENT ANALYSIS:")
    keywords = ['admission', 'requirement', 'toefl', 'ielts', 'gre', 'deadline', 'fee', 'graduate']
    for keyword in keywords:
        count = extracted_content.lower().count(keyword)
        print(f"  '{keyword}': {count} occurrences")

    print(f"\n💡 RECOMMENDATION:")
    if len(extracted_content) < 500:
        print("  ⚠️  Extracted content too short - HTML parser needs improvement")
    elif not any(kw in extracted_content.lower() for kw in keywords):
        print("  ⚠️  No admission keywords found - wrong page or complex HTML structure")
    else:
        print("  ✅ Content looks good for LLM processing")

if __name__ == "__main__":
    asyncio.run(debug_stanford_html())