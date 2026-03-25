#!/usr/bin/env python3
"""
Debug what's actually on the working requirement pages
"""

import asyncio
import aiohttp
from bs4 import BeautifulSoup

async def debug_working_sources():
    """Debug the content of working requirement sources"""

    url = "https://gradadmissions.stanford.edu/applying/international-applicants"

    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            if response.status == 200:
                html = await response.text()
                soup = BeautifulSoup(html, 'html.parser')

                print(f"🔍 DEBUGGING: {url}")
                print("=" * 80)

                # Get text content
                text_content = soup.get_text()

                print(f"📊 PAGE STATS:")
                print(f"  HTML length: {len(html):,} characters")
                print(f"  Text length: {len(text_content):,} characters")

                # Show first 2000 characters of text
                print(f"\n📄 FIRST 2000 CHARACTERS:")
                print("-" * 40)
                print(text_content[:2000])
                print("-" * 40)

                # Search for key terms and show context
                key_terms = ['toefl', 'ielts', 'gre', 'fee', 'deadline']

                for term in key_terms:
                    count = text_content.lower().count(term)
                    if count > 0:
                        print(f"\n🎯 FOUND '{term.upper()}' ({count} times):")

                        # Find context around each occurrence
                        text_lower = text_content.lower()
                        start = 0
                        for i in range(min(3, count)):  # Show first 3 occurrences
                            pos = text_lower.find(term, start)
                            if pos != -1:
                                # Show 100 characters before and after
                                context_start = max(0, pos - 100)
                                context_end = min(len(text_content), pos + 100)
                                context = text_content[context_start:context_end]
                                print(f"  Context {i+1}: ...{context}...")
                                start = pos + 1

if __name__ == "__main__":
    asyncio.run(debug_working_sources())