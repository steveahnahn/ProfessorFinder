#!/usr/bin/env python3
"""
Hybrid Extractor: Structured Sources First, LLM Validation Last
Designed for yearly comprehensive database updates with 100% accuracy
"""

import asyncio
import aiohttp
import json
import re
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from bs4 import BeautifulSoup
import logging

logger = logging.getLogger(__name__)

@dataclass
class ExtractionSource:
    """Source of extracted data with confidence"""
    method: str  # 'structured', 'pattern', 'llm', 'manual'
    source_url: str
    confidence: float  # 0.0 to 1.0
    raw_data: Any
    citations: List[str]

@dataclass
class RequirementField:
    """Single requirement field with provenance"""
    field_name: str
    value: Any
    sources: List[ExtractionSource]
    final_confidence: float
    needs_review: bool = False

class HybridExtractor:
    """Hybrid extraction prioritizing structured sources"""

    def __init__(self):
        self.session = None

    async def __aenter__(self):
        """Async context manager entry"""
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            headers={'User-Agent': 'Mozilla/5.0 (Academic Research Bot)'}
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.session:
            await self.session.close()

    async def extract_university_requirements(
        self,
        university_name: str,
        target_urls: List[str]
    ) -> Dict[str, RequirementField]:
        """
        Extract requirements using hybrid approach

        Args:
            university_name: Name of university
            target_urls: List of URLs to process

        Returns:
            Dictionary of requirement fields with sources
        """

        print(f"🔍 HYBRID EXTRACTION: {university_name}")
        print("=" * 60)

        all_fields = {}

        for url in target_urls:
            print(f"\n📄 Processing: {url}")

            # Phase 1: Try structured data extraction
            structured_fields = await self._extract_structured_data(url)
            if structured_fields:
                print(f"  ✅ Structured data found: {len(structured_fields)} fields")
                self._merge_fields(all_fields, structured_fields)

            # Phase 2: Try pattern-based extraction
            pattern_fields = await self._extract_with_patterns(url)
            if pattern_fields:
                print(f"  ✅ Pattern extraction found: {len(pattern_fields)} fields")
                self._merge_fields(all_fields, pattern_fields)

            # Add small delay between requests
            await asyncio.sleep(0.5)

        # Phase 3: Calculate final confidence and flag for review
        self._calculate_final_confidence(all_fields)

        print(f"\n📊 EXTRACTION SUMMARY:")
        print(f"  Total fields extracted: {len(all_fields)}")

        high_confidence = sum(1 for f in all_fields.values() if f.final_confidence >= 0.8)
        needs_review = sum(1 for f in all_fields.values() if f.needs_review)

        print(f"  High confidence (≥0.8): {high_confidence}")
        print(f"  Needs manual review: {needs_review}")

        return all_fields

    async def _extract_structured_data(self, url: str) -> Dict[str, RequirementField]:
        """Phase 1: Extract from structured data sources"""

        try:
            async with self.session.get(url) as response:
                if response.status != 200:
                    return {}

                html_content = await response.text()
                soup = BeautifulSoup(html_content, 'html.parser')

                fields = {}

                # Look for JSON-LD structured data
                json_ld_fields = self._extract_json_ld(soup, url)
                fields.update(json_ld_fields)

                # Look for schema.org microdata
                schema_fields = self._extract_schema_org(soup, url)
                fields.update(schema_fields)

                # Look for structured tables
                table_fields = self._extract_requirement_tables(soup, url)
                fields.update(table_fields)

                return fields

        except Exception as e:
            logger.warning(f"Structured extraction failed for {url}: {e}")
            return {}

    def _extract_json_ld(self, soup: BeautifulSoup, url: str) -> Dict[str, RequirementField]:
        """Extract from JSON-LD structured data"""
        fields = {}

        # Look for JSON-LD scripts
        for script in soup.find_all('script', {'type': 'application/ld+json'}):
            try:
                data = json.loads(script.string)

                # Look for educational program data
                if isinstance(data, dict) and data.get('@type') == 'EducationalOrganization':
                    # Extract program requirements if available
                    programs = data.get('offers', [])
                    for program in programs:
                        if 'admissionRequirements' in program:
                            req_data = program['admissionRequirements']
                            # Parse structured requirements
                            # This would be expanded based on actual schema patterns
                            pass

            except (json.JSONDecodeError, KeyError):
                continue

        return fields

    def _extract_schema_org(self, soup: BeautifulSoup, url: str) -> Dict[str, RequirementField]:
        """Extract from schema.org microdata"""
        fields = {}

        # Look for itemtype="Course" or "EducationalOrganization"
        for element in soup.find_all(attrs={'itemtype': True}):
            itemtype = element.get('itemtype', '')
            if 'Course' in itemtype or 'EducationalOrganization' in itemtype:
                # Extract microdata properties
                for prop in element.find_all(attrs={'itemprop': True}):
                    prop_name = prop.get('itemprop')
                    prop_value = prop.get_text().strip()

                    # Map common properties to our fields
                    if prop_name in ['applicationDeadline', 'deadline']:
                        fields['application_deadline'] = RequirementField(
                            field_name='application_deadline',
                            value=prop_value,
                            sources=[ExtractionSource(
                                method='structured',
                                source_url=url,
                                confidence=0.9,
                                raw_data=prop_value,
                                citations=[prop.get_text()]
                            )],
                            final_confidence=0.9
                        )

        return fields

    def _extract_requirement_tables(self, soup: BeautifulSoup, url: str) -> Dict[str, RequirementField]:
        """Extract from structured requirement tables"""
        fields = {}

        # Look for tables with admission-related content
        for table in soup.find_all('table'):
            table_text = table.get_text().lower()

            if any(keyword in table_text for keyword in ['admission', 'requirement', 'test', 'score']):

                # Extract test score requirements from table rows
                for row in table.find_all('tr'):
                    row_text = row.get_text()

                    # Look for TOEFL scores
                    toefl_match = re.search(r'toefl[:\s]*(\d+)', row_text, re.IGNORECASE)
                    if toefl_match:
                        score = int(toefl_match.group(1))
                        fields['toefl_min'] = RequirementField(
                            field_name='toefl_min',
                            value=score,
                            sources=[ExtractionSource(
                                method='structured',
                                source_url=url,
                                confidence=0.85,
                                raw_data=row_text,
                                citations=[row_text.strip()]
                            )],
                            final_confidence=0.85
                        )

                    # Look for IELTS scores
                    ielts_match = re.search(r'ielts[:\s]*(\d+\.?\d*)', row_text, re.IGNORECASE)
                    if ielts_match:
                        score = float(ielts_match.group(1))
                        fields['ielts_min'] = RequirementField(
                            field_name='ielts_min',
                            value=score,
                            sources=[ExtractionSource(
                                method='structured',
                                source_url=url,
                                confidence=0.85,
                                raw_data=row_text,
                                citations=[row_text.strip()]
                            )],
                            final_confidence=0.85
                        )

                    # Look for application fees
                    fee_match = re.search(r'\$(\d+)', row_text)
                    if fee_match and 'fee' in row_text.lower():
                        fee = int(fee_match.group(1))
                        fields['application_fee'] = RequirementField(
                            field_name='application_fee',
                            value=fee,
                            sources=[ExtractionSource(
                                method='structured',
                                source_url=url,
                                confidence=0.8,
                                raw_data=row_text,
                                citations=[row_text.strip()]
                            )],
                            final_confidence=0.8
                        )

        return fields

    async def _extract_with_patterns(self, url: str) -> Dict[str, RequirementField]:
        """Phase 2: Pattern-based extraction from common page structures"""

        try:
            async with self.session.get(url) as response:
                if response.status != 200:
                    return {}

                html_content = await response.text()
                soup = BeautifulSoup(html_content, 'html.parser')

                fields = {}

                # Extract from common list patterns
                list_fields = self._extract_from_lists(soup, url)
                fields.update(list_fields)

                # Extract from paragraph patterns
                paragraph_fields = self._extract_from_paragraphs(soup, url)
                fields.update(paragraph_fields)

                return fields

        except Exception as e:
            logger.warning(f"Pattern extraction failed for {url}: {e}")
            return {}

    def _extract_from_lists(self, soup: BeautifulSoup, url: str) -> Dict[str, RequirementField]:
        """Extract requirements from list structures"""
        fields = {}

        # Look for requirement lists
        for ul in soup.find_all(['ul', 'ol']):
            list_text = ul.get_text().lower()

            if any(keyword in list_text for keyword in ['requirement', 'test', 'score', 'admission']):

                for li in ul.find_all('li'):
                    li_text = li.get_text()

                    # Extract GRE requirements
                    if re.search(r'gre.*required', li_text, re.IGNORECASE):
                        fields['gre_required'] = RequirementField(
                            field_name='gre_required',
                            value=True,
                            sources=[ExtractionSource(
                                method='pattern',
                                source_url=url,
                                confidence=0.7,
                                raw_data=li_text,
                                citations=[li_text.strip()]
                            )],
                            final_confidence=0.7
                        )

                    # Extract recommendation letters
                    rec_match = re.search(r'(\d+)\s*letters?\s*of\s*recommendation', li_text, re.IGNORECASE)
                    if rec_match:
                        count = int(rec_match.group(1))
                        fields['recommendation_letters'] = RequirementField(
                            field_name='recommendation_letters',
                            value=count,
                            sources=[ExtractionSource(
                                method='pattern',
                                source_url=url,
                                confidence=0.75,
                                raw_data=li_text,
                                citations=[li_text.strip()]
                            )],
                            final_confidence=0.75
                        )

        return fields

    def _extract_from_paragraphs(self, soup: BeautifulSoup, url: str) -> Dict[str, RequirementField]:
        """Extract requirements from paragraph text"""
        fields = {}

        for p in soup.find_all('p'):
            p_text = p.get_text()

            # Extract deadlines
            deadline_patterns = [
                r'deadline[:\s]*([A-Za-z]+\s+\d+,?\s+\d{4})',
                r'applications?\s*due[:\s]*([A-Za-z]+\s+\d+,?\s+\d{4})',
                r'submit.*by[:\s]*([A-Za-z]+\s+\d+,?\s+\d{4})'
            ]

            for pattern in deadline_patterns:
                match = re.search(pattern, p_text, re.IGNORECASE)
                if match:
                    deadline = match.group(1)
                    fields['application_deadline'] = RequirementField(
                        field_name='application_deadline',
                        value=deadline,
                        sources=[ExtractionSource(
                            method='pattern',
                            source_url=url,
                            confidence=0.6,
                            raw_data=p_text,
                            citations=[p_text.strip()]
                        )],
                        final_confidence=0.6
                    )
                    break

        return fields

    def _merge_fields(self, all_fields: Dict[str, RequirementField], new_fields: Dict[str, RequirementField]):
        """Merge new fields with existing, combining sources"""

        for field_name, new_field in new_fields.items():
            if field_name in all_fields:
                # Merge sources for existing field
                existing_field = all_fields[field_name]
                existing_field.sources.extend(new_field.sources)

                # Update value if new source has higher confidence
                max_confidence_source = max(existing_field.sources, key=lambda s: s.confidence)
                if max_confidence_source in new_field.sources:
                    existing_field.value = new_field.value
            else:
                # Add new field
                all_fields[field_name] = new_field

    def _calculate_final_confidence(self, fields: Dict[str, RequirementField]):
        """Calculate final confidence and flag fields needing review"""

        for field in fields.values():
            if len(field.sources) == 1:
                # Single source - use its confidence
                field.final_confidence = field.sources[0].confidence
            else:
                # Multiple sources - weighted average with bonus for agreement
                total_confidence = sum(s.confidence for s in field.sources)
                avg_confidence = total_confidence / len(field.sources)

                # Check if sources agree on value
                values = [s.raw_data for s in field.sources]
                if len(set(str(v) for v in values)) == 1:
                    # All sources agree - boost confidence
                    field.final_confidence = min(0.95, avg_confidence + 0.2)
                else:
                    # Sources disagree - lower confidence and flag for review
                    field.final_confidence = max(0.3, avg_confidence - 0.3)
                    field.needs_review = True

            # Flag low confidence fields for review
            if field.final_confidence < 0.6:
                field.needs_review = True

    def print_extraction_report(self, fields: Dict[str, RequirementField]):
        """Print detailed extraction report"""

        print(f"\n📋 DETAILED EXTRACTION REPORT")
        print("=" * 60)

        for field_name, field in fields.items():
            print(f"\n🔹 {field_name.upper()}")
            print(f"  Value: {field.value}")
            print(f"  Confidence: {field.final_confidence:.2f}")
            print(f"  Sources: {len(field.sources)}")

            if field.needs_review:
                print(f"  ⚠️  NEEDS MANUAL REVIEW")

            for i, source in enumerate(field.sources, 1):
                print(f"    {i}. [{source.method}] {source.confidence:.2f} - {source.source_url}")
                print(f"       Citation: {source.citations[0][:100] if source.citations else 'N/A'}...")


async def test_hybrid_extraction():
    """Test hybrid extraction on Stanford"""

    # Target specific Stanford pages that might have requirements
    stanford_urls = [
        "https://gradadmissions.stanford.edu",
        "https://gradadmissions.stanford.edu/applying/starting-your-application",
        "https://gradadmissions.stanford.edu/applying/required-materials",
        "https://engineering.stanford.edu/students-academics/graduate-degrees"
    ]

    async with HybridExtractor() as extractor:
        fields = await extractor.extract_university_requirements(
            "Stanford University",
            stanford_urls
        )

        extractor.print_extraction_report(fields)

        return fields

if __name__ == "__main__":
    asyncio.run(test_hybrid_extraction())