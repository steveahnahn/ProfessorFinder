#!/usr/bin/env python3
"""
Test the unified discovery engine
"""

import asyncio
import json
from discovery.unified_engine import UnifiedDiscoveryEngine

async def test_discovery():
    """Test discovery engine on Stanford"""

    print("🔍 TESTING UNIFIED DISCOVERY ENGINE")
    print("=" * 50)

    async with UnifiedDiscoveryEngine(cache_enabled=False) as engine:
        # Test single university discovery
        print("\n📚 Testing Stanford University discovery...")

        try:
            discovered_urls = await engine.discover_university(
                "Stanford University",
                max_urls=15,
                max_depth=2
            )

            print(f"✅ Discovered {len(discovered_urls)} URLs")

            # Group by page type
            by_type = {}
            for url in discovered_urls:
                page_type = url.page_type
                if page_type not in by_type:
                    by_type[page_type] = []
                by_type[page_type].append(url)

            print(f"\n📊 Results by type:")
            for page_type, urls in by_type.items():
                print(f"  {page_type}: {len(urls)} URLs")

            print(f"\n🎯 Top discovered URLs:")
            for i, url in enumerate(discovered_urls[:10], 1):
                print(f"  {i:2d}. [{url.page_type}] {url.url}")
                print(f"      Confidence: {url.confidence:.2f} | Method: {url.discovery_method}")
                if url.title:
                    print(f"      Title: {url.title[:60]}...")

            # Test admissions page filtering
            admissions_pages = [url for url in discovered_urls if url.page_type == "admissions"]
            print(f"\n🎓 Found {len(admissions_pages)} admissions pages:")
            for page in admissions_pages:
                print(f"  • {page.url} (confidence: {page.confidence:.2f})")

            # Show available universities
            print(f"\n🏛️ Available universities for discovery:")
            university_list = engine.get_university_list()
            for i, university in enumerate(university_list, 1):
                print(f"  {i}. {university}")

        except Exception as e:
            print(f"❌ Discovery failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_discovery())