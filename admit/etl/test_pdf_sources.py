#!/usr/bin/env python3
"""
Test for PDF catalogs and fact sheets that might contain structured requirements
"""

import asyncio
import aiohttp
import re

async def test_pdf_sources():
    """Test for PDF admissions documents"""

    # Common PDF patterns universities use
    pdf_patterns = [
        # Stanford patterns
        "https://gradadmissions.stanford.edu/sites/default/files/",
        "https://stanford.edu/sites/default/files/",

        # MIT patterns
        "https://gradadmissions.mit.edu/sites/default/files/",
        "https://web.mit.edu/admissions/graduate/",

        # Berkeley patterns
        "https://grad.berkeley.edu/sites/default/files/",
        "https://www.berkeley.edu/admissions/"
    ]

    # Also test for specific known documents
    test_urls = [
        # Stanford
        "https://gradadmissions.stanford.edu/applying/required-materials",
        "https://gradadmissions.stanford.edu/sites/g/files/sbiybj15971/f/admissions_info.pdf",

        # MIT
        "https://gradadmissions.mit.edu/general-application-process",
        "https://gradadmissions.mit.edu/sites/default/files/admissions-requirements.pdf",

        # Berkeley
        "https://grad.berkeley.edu/admissions/apply/",
        "https://grad.berkeley.edu/sites/default/files/graduate-requirements.pdf"
    ]

    async with aiohttp.ClientSession() as session:
        print("🔍 TESTING FOR PDF ADMISSIONS DOCUMENTS")
        print("=" * 50)

        for url in test_urls:
            await test_url_for_requirements(session, url)

async def test_url_for_requirements(session, url):
    """Test if URL contains requirement information"""

    try:
        async with session.get(url) as response:
            print(f"\n📄 Testing: {url}")
            print(f"   Status: {response.status}")

            if response.status == 200:
                content_type = response.headers.get('content-type', '')

                if 'pdf' in content_type:
                    print(f"   ✅ PDF found! Size: {len(await response.read())} bytes")
                    # In real implementation, would parse PDF for requirements

                elif 'html' in content_type:
                    html = await response.text()

                    # Quick check for requirements content
                    text = html.lower()
                    indicators = ['toefl', 'ielts', 'gre', 'application fee', 'deadline']
                    found_indicators = [ind for ind in indicators if ind in text]

                    if found_indicators:
                        print(f"   ✅ Requirements content found: {found_indicators}")

                        # Look for PDF links on this page
                        pdf_links = re.findall(r'href="([^"]*\.pdf[^"]*)"', html, re.IGNORECASE)
                        if pdf_links:
                            print(f"   📎 PDF links found: {len(pdf_links)}")
                            for pdf_link in pdf_links[:3]:
                                print(f"      {pdf_link}")
                    else:
                        print(f"   ❌ No requirements content")
            else:
                print(f"   ❌ Failed to fetch")

    except Exception as e:
        print(f"   ❌ Error: {e}")

# Also test a manual approach - direct search for known requirement types
async def test_specific_requirement_searches():
    """Test searching for specific requirement types"""

    print(f"\n🎯 TESTING SPECIFIC REQUIREMENT SEARCHES")
    print("=" * 50)

    # Test searches that often work
    search_urls = [
        # Stanford TOEFL requirements
        "https://gradadmissions.stanford.edu/applying/international-applicants",

        # MIT application requirements
        "https://gradadmissions.mit.edu/general-application-process/application-requirements",

        # Berkeley admissions requirements
        "https://grad.berkeley.edu/admissions/apply/requirements/"
    ]

    async with aiohttp.ClientSession() as session:
        for url in search_urls:
            await test_url_for_requirements(session, url)

if __name__ == "__main__":
    asyncio.run(test_pdf_sources())
    print()
    asyncio.run(test_specific_requirement_searches())