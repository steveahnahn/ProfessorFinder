#!/usr/bin/env python3
"""
Extract real requirements from working university sources
"""

import asyncio
import aiohttp
import re
from bs4 import BeautifulSoup

async def extract_real_requirements():
    """Extract from working university requirement sources"""

    sources = [
        {
            'name': 'Stanford International Applicants',
            'url': 'https://gradadmissions.stanford.edu/applying/international-applicants',
            'type': 'international_requirements'
        },
        {
            'name': 'MIT Application Requirements',
            'url': 'https://gradadmissions.mit.edu/general-application-process',
            'type': 'general_requirements'
        }
    ]

    async with aiohttp.ClientSession() as session:
        for source in sources:
            print(f"\n🎯 EXTRACTING FROM: {source['name']}")
            print("=" * 60)

            requirements = await extract_from_source(session, source)

            if requirements:
                print(f"✅ Successfully extracted {len(requirements)} requirements:")
                for req_type, req_value in requirements.items():
                    print(f"  📋 {req_type}: {req_value['value']}")
                    print(f"      Citation: {req_value['citation'][:100]}...")
                    print(f"      Confidence: {req_value['confidence']}")
            else:
                print(f"❌ No requirements extracted")

async def extract_from_source(session, source):
    """Extract requirements from a specific source"""

    try:
        async with session.get(source['url']) as response:
            if response.status != 200:
                return {}

            html = await response.text()
            soup = BeautifulSoup(html, 'html.parser')

            requirements = {}

            # Extract TOEFL requirements
            toefl_req = extract_toefl_requirements(soup)
            if toefl_req:
                requirements['toefl_min'] = toefl_req

            # Extract IELTS requirements
            ielts_req = extract_ielts_requirements(soup)
            if ielts_req:
                requirements['ielts_min'] = ielts_req

            # Extract GRE requirements
            gre_req = extract_gre_requirements(soup)
            if gre_req:
                requirements['gre_status'] = gre_req

            # Extract application fees
            fee_req = extract_application_fee(soup)
            if fee_req:
                requirements['application_fee'] = fee_req

            # Extract deadlines
            deadline_req = extract_deadlines(soup)
            if deadline_req:
                requirements['deadlines'] = deadline_req

            return requirements

    except Exception as e:
        print(f"Error extracting from {source['url']}: {e}")
        return {}

def extract_toefl_requirements(soup):
    """Extract TOEFL score requirements"""

    # Look for TOEFL mentions with scores
    text_content = soup.get_text()

    # Pattern 1: "TOEFL: 100" or "TOEFL score of 100"
    toefl_patterns = [
        r'toefl[:\s]*(?:score[:\s]*(?:of[:\s]*)?)?(\d+)',
        r'toefl[:\s]*(?:ibt[:\s]*)?(\d+)',
        r'minimum[:\s]*toefl[:\s]*(?:score[:\s]*)?(?:of[:\s]*)?(\d+)'
    ]

    for pattern in toefl_patterns:
        match = re.search(pattern, text_content, re.IGNORECASE)
        if match:
            score = int(match.group(1))
            if 60 <= score <= 120:  # Valid TOEFL range
                # Find the context paragraph
                context = find_context_for_match(soup, match.group(0))
                return {
                    'value': score,
                    'citation': context,
                    'confidence': 0.8
                }

    return None

def extract_ielts_requirements(soup):
    """Extract IELTS score requirements"""

    text_content = soup.get_text()

    # Pattern: "IELTS: 7.0" or "IELTS score of 7.0"
    ielts_patterns = [
        r'ielts[:\s]*(?:score[:\s]*(?:of[:\s]*)?)?(\d+\.?\d*)',
        r'minimum[:\s]*ielts[:\s]*(?:score[:\s]*)?(?:of[:\s]*)?(\d+\.?\d*)'
    ]

    for pattern in ielts_patterns:
        match = re.search(pattern, text_content, re.IGNORECASE)
        if match:
            score = float(match.group(1))
            if 1.0 <= score <= 9.0:  # Valid IELTS range
                context = find_context_for_match(soup, match.group(0))
                return {
                    'value': score,
                    'citation': context,
                    'confidence': 0.8
                }

    return None

def extract_gre_requirements(soup):
    """Extract GRE requirements"""

    text_content = soup.get_text()

    # Look for GRE requirement status
    gre_patterns = [
        (r'gre[:\s]*(?:is[:\s]*)?required', 'required'),
        (r'gre[:\s]*(?:is[:\s]*)?not[:\s]*required', 'not_required'),
        (r'gre[:\s]*(?:is[:\s]*)?optional', 'optional'),
        (r'no[:\s]*gre[:\s]*required', 'not_required')
    ]

    for pattern, status in gre_patterns:
        match = re.search(pattern, text_content, re.IGNORECASE)
        if match:
            context = find_context_for_match(soup, match.group(0))
            return {
                'value': status,
                'citation': context,
                'confidence': 0.7
            }

    return None

def extract_application_fee(soup):
    """Extract application fee"""

    text_content = soup.get_text()

    # Look for application fees
    fee_patterns = [
        r'application[:\s]*fee[:\s]*\$(\d+)',
        r'fee[:\s]*\$(\d+)',
        r'\$(\d+)[:\s]*application[:\s]*fee'
    ]

    for pattern in fee_patterns:
        match = re.search(pattern, text_content, re.IGNORECASE)
        if match:
            fee = int(match.group(1))
            if 10 <= fee <= 500:  # Reasonable fee range
                context = find_context_for_match(soup, match.group(0))
                return {
                    'value': fee,
                    'citation': context,
                    'confidence': 0.8
                }

    return None

def extract_deadlines(soup):
    """Extract application deadlines"""

    text_content = soup.get_text()

    # Look for deadline patterns
    deadline_patterns = [
        r'deadline[:\s]*([A-Za-z]+\s+\d+,?\s+\d{4})',
        r'due[:\s]*([A-Za-z]+\s+\d+,?\s+\d{4})',
        r'applications?[:\s]*due[:\s]*([A-Za-z]+\s+\d+,?\s+\d{4})'
    ]

    deadlines = []
    for pattern in deadline_patterns:
        matches = re.finditer(pattern, text_content, re.IGNORECASE)
        for match in matches:
            deadline = match.group(1)
            context = find_context_for_match(soup, match.group(0))
            deadlines.append({
                'value': deadline,
                'citation': context,
                'confidence': 0.6
            })

    if deadlines:
        return {
            'value': deadlines,
            'citation': f"Found {len(deadlines)} deadlines",
            'confidence': 0.6
        }

    return None

def find_context_for_match(soup, matched_text):
    """Find the paragraph context for a matched text"""

    # Find all text nodes and locate the one containing our match
    for element in soup.find_all(['p', 'li', 'div', 'td']):
        element_text = element.get_text()
        if matched_text.lower() in element_text.lower():
            # Return a reasonable context length
            return element_text.strip()[:200]

    return matched_text

if __name__ == "__main__":
    asyncio.run(extract_real_requirements())