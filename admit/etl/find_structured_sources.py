#!/usr/bin/env python3
"""
Find actual structured data sources at universities
Look for catalogs, handbooks, fact sheets, application portals
"""

import asyncio
import aiohttp
import re
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

async def find_structured_sources():
    """Find structured admissions data sources"""

    universities = [
        ("Stanford", "https://stanford.edu"),
        ("MIT", "https://web.mit.edu"),
        ("Berkeley", "https://berkeley.edu")
    ]

    async with aiohttp.ClientSession() as session:
        for name, base_url in universities:
            print(f"\n🎯 SEARCHING {name.upper()} FOR STRUCTURED SOURCES")
            print("=" * 60)

            # Search for common structured data patterns
            structured_sources = await find_university_structured_data(session, name, base_url)

            if structured_sources:
                print(f"✅ Found {len(structured_sources)} potential sources:")
                for source in structured_sources:
                    print(f"  📄 {source['type']}: {source['url']}")
                    print(f"     Title: {source['title']}")
                    print(f"     Confidence: {source['confidence']}")
            else:
                print(f"❌ No structured sources found")

async def find_university_structured_data(session, university_name, base_url):
    """Find structured data sources for a university"""

    sources = []

    # 1. Look for academic catalog
    catalog_urls = await search_for_catalogs(session, base_url)
    sources.extend(catalog_urls)

    # 2. Look for admissions handbooks
    handbook_urls = await search_for_handbooks(session, base_url)
    sources.extend(handbook_urls)

    # 3. Look for graduate school pages
    grad_urls = await search_for_graduate_pages(session, base_url)
    sources.extend(grad_urls)

    # 4. Look for application portals
    portal_urls = await search_for_application_portals(session, base_url)
    sources.extend(portal_urls)

    return sources

async def search_for_catalogs(session, base_url):
    """Search for academic catalogs"""
    sources = []

    try:
        # Get main page and look for catalog links
        async with session.get(base_url) as response:
            if response.status != 200:
                return sources

            html = await response.text()
            soup = BeautifulSoup(html, 'html.parser')

            # Look for links containing catalog keywords
            catalog_keywords = ['catalog', 'bulletin', 'handbook', 'academic guide', 'course catalog']

            for link in soup.find_all('a', href=True):
                link_text = link.get_text().lower()
                href = link['href']

                for keyword in catalog_keywords:
                    if keyword in link_text and len(link_text) < 100:
                        full_url = urljoin(base_url, href)

                        # Check if this looks like a catalog
                        confidence = calculate_catalog_confidence(link_text, href)

                        if confidence > 0.5:
                            sources.append({
                                'type': 'Academic Catalog',
                                'url': full_url,
                                'title': link.get_text().strip(),
                                'confidence': confidence
                            })

    except Exception as e:
        print(f"Error searching catalogs: {e}")

    return sources

async def search_for_handbooks(session, base_url):
    """Search for admissions handbooks and guides"""
    sources = []

    # Common handbook search patterns
    handbook_patterns = [
        '/admissions/handbook',
        '/graduate/handbook',
        '/admissions/guide',
        '/graduate/admissions'
    ]

    for pattern in handbook_patterns:
        test_url = base_url.rstrip('/') + pattern

        try:
            async with session.get(test_url) as response:
                if response.status == 200:
                    # Check if this page contains requirements
                    html = await response.text()
                    if contains_requirements_content(html):
                        sources.append({
                            'type': 'Admissions Handbook',
                            'url': test_url,
                            'title': f'Admissions Guide - {pattern}',
                            'confidence': 0.8
                        })
        except:
            continue

    return sources

async def search_for_graduate_pages(session, base_url):
    """Search for graduate school specific pages"""
    sources = []

    try:
        # Look for graduate school subdomain or path
        grad_urls = [
            f"https://grad.{urlparse(base_url).netloc}",
            f"https://graduate.{urlparse(base_url).netloc}",
            f"{base_url}/graduate",
            f"{base_url}/grad"
        ]

        for grad_url in grad_urls:
            try:
                async with session.get(grad_url) as response:
                    if response.status == 200:
                        html = await response.text()
                        soup = BeautifulSoup(html, 'html.parser')

                        # Look for admissions or requirements pages
                        for link in soup.find_all('a', href=True):
                            link_text = link.get_text().lower()
                            if any(word in link_text for word in ['admission', 'requirement', 'apply']):
                                if len(link_text) < 80:  # Reasonable link text length
                                    full_url = urljoin(grad_url, link['href'])
                                    sources.append({
                                        'type': 'Graduate Admissions Page',
                                        'url': full_url,
                                        'title': link.get_text().strip(),
                                        'confidence': 0.7
                                    })

            except:
                continue

    except Exception as e:
        print(f"Error searching graduate pages: {e}")

    return sources[:5]  # Limit results

async def search_for_application_portals(session, base_url):
    """Search for application portals and forms"""
    sources = []

    try:
        async with session.get(base_url) as response:
            if response.status != 200:
                return sources

            html = await response.text()
            soup = BeautifulSoup(html, 'html.parser')

            # Look for application portal links
            portal_keywords = ['apply now', 'application portal', 'online application', 'apply online']

            for link in soup.find_all('a', href=True):
                link_text = link.get_text().lower()
                href = link['href']

                for keyword in portal_keywords:
                    if keyword in link_text:
                        full_url = urljoin(base_url, href)
                        sources.append({
                            'type': 'Application Portal',
                            'url': full_url,
                            'title': link.get_text().strip(),
                            'confidence': 0.9
                        })

    except Exception as e:
        print(f"Error searching portals: {e}")

    return sources

def calculate_catalog_confidence(link_text, href):
    """Calculate confidence that this is an academic catalog"""
    confidence = 0.0

    # Positive indicators
    if 'catalog' in link_text:
        confidence += 0.4
    if 'academic' in link_text:
        confidence += 0.2
    if 'bulletin' in link_text:
        confidence += 0.3
    if 'graduate' in link_text:
        confidence += 0.2

    # URL indicators
    if 'catalog' in href:
        confidence += 0.3
    if '.pdf' in href:
        confidence += 0.2

    # Negative indicators
    if 'undergraduate' in link_text and 'graduate' not in link_text:
        confidence -= 0.3
    if len(link_text) > 100:
        confidence -= 0.2

    return min(1.0, max(0.0, confidence))

def contains_requirements_content(html):
    """Check if HTML contains admissions requirements"""
    text = html.lower()
    requirement_indicators = [
        'toefl', 'ielts', 'gre', 'gmat',
        'application fee', 'deadline',
        'letters of recommendation',
        'statement of purpose',
        'minimum gpa'
    ]

    return sum(1 for indicator in requirement_indicators if indicator in text) >= 3

if __name__ == "__main__":
    asyncio.run(find_structured_sources())