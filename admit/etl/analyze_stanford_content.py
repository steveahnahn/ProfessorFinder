#!/usr/bin/env python3
"""
Analyze what's actually on Stanford pages to understand extraction challenges
"""

import asyncio
import aiohttp
from bs4 import BeautifulSoup

async def analyze_stanford_pages():
    """Analyze Stanford page content to understand extraction challenges"""

    urls = [
        "https://gradadmissions.stanford.edu",
        "https://www.gsb.stanford.edu/programs/mba/admission"
    ]

    async with aiohttp.ClientSession() as session:
        for url in urls:
            print(f"\n🔍 ANALYZING: {url}")
            print("=" * 80)

            try:
                async with session.get(url) as response:
                    if response.status != 200:
                        print(f"❌ Failed to fetch: {response.status}")
                        continue

                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')

                    # Check for structured data
                    json_ld = soup.find_all('script', {'type': 'application/ld+json'})
                    schema_org = soup.find_all(attrs={'itemtype': True})

                    print(f"📊 PAGE ANALYSIS:")
                    print(f"  HTML Length: {len(html):,} characters")
                    print(f"  JSON-LD Scripts: {len(json_ld)}")
                    print(f"  Schema.org Elements: {len(schema_org)}")

                    # Look for requirement keywords
                    text_content = soup.get_text().lower()
                    keywords = {
                        'toefl': text_content.count('toefl'),
                        'ielts': text_content.count('ielts'),
                        'gre': text_content.count('gre'),
                        'requirement': text_content.count('requirement'),
                        'deadline': text_content.count('deadline'),
                        'fee': text_content.count('fee'),
                        'application': text_content.count('application')
                    }

                    print(f"  Keyword Occurrences:")
                    for word, count in keywords.items():
                        print(f"    {word}: {count}")

                    # Look for tables and lists
                    tables = soup.find_all('table')
                    lists = soup.find_all(['ul', 'ol'])

                    print(f"  Tables: {len(tables)}")
                    print(f"  Lists: {len(lists)}")

                    # Show sample content around requirements
                    if 'requirement' in text_content:
                        # Find paragraphs containing "requirement"
                        req_paragraphs = []
                        for p in soup.find_all('p'):
                            if 'requirement' in p.get_text().lower():
                                req_paragraphs.append(p.get_text().strip())

                        if req_paragraphs:
                            print(f"\n📝 SAMPLE REQUIREMENT CONTENT:")
                            for i, para in enumerate(req_paragraphs[:3], 1):
                                print(f"  {i}. {para[:200]}...")

                    # Check if this looks like a specific requirements page
                    page_title = soup.find('title')
                    h1_tags = soup.find_all('h1')

                    print(f"\n🎯 PAGE TYPE ANALYSIS:")
                    print(f"  Title: {page_title.get_text() if page_title else 'None'}")
                    if h1_tags:
                        print(f"  H1 Headers: {[h1.get_text().strip() for h1 in h1_tags[:3]]}")

                    # Determine if this is a general page or specific requirements
                    is_specific = any(term in text_content for term in [
                        'toefl score', 'ielts score', 'application fee', 'minimum gpa'
                    ])

                    print(f"  Contains specific requirements: {is_specific}")

            except Exception as e:
                print(f"❌ Error analyzing {url}: {e}")

if __name__ == "__main__":
    asyncio.run(analyze_stanford_pages())